"""The ranch country's power line as one network. Called by place.py, which has the ground; python rural_lines.py <Import folder> prints every span and what it clears.

The export's 76 poles are single runs: wherever two of them stood further apart than a span the wires stopped dead at a pole, and three poles had none at all (0.96). LINKS strings the runs together, with new
poles between them; the one end left ends as lines do: on bells, with a guy wire to the ground behind it. Wherever a farm, a house or the gas station stands, a transformer on the line feeds it.

Writes to World/Scatter, in the scatter's form (scatter.py): poles (the export's), line_poles (new ones), yard_poles, guy_anchor, service_mast, yard_lamp; and as pieces from point to point (x0, y0, z0, x1, y1, z1;
z south): wires (the conductors, sixteen pieces each: birds_make.py counts on that), wires_service (the black cables to the walls), wires_guy. Its random numbers are its own."""
import json
import math
import os
import sys

import numpy as np

WIRE, ACROSS, LONGEST = 9.72, 1.05, 82.0     # the conductors on the insulators, their spread, the longest gap the export's own runs span
SHAFT = -0.1535                              # the shaft's axis behind the arm's middle (rural_poles.py, pole_shaft)
SECOND = 0.90                                # how far below the first arm a corner's second one hangs (rural_poles.py, pole_5)
GONE = (2,)                                  # stood alone in a meadow three hundred metres from the next pole
# Runs that join: a number is the export's pole, a pair a new one (x east, z south).
LINKS = ((1, (165, 25), (222, 25), 45), (3, (520, 2), 4), (6, (637, 206), (627, 267), 7), (7, (566, 371), (512, 407), 8), (49, 12), (12, (166, 368), 50), (50, 11), (37, (-574, -3), 38), (44, 73), (75, 20), (0, 18),
         (46, (270, 128), 47), (51, (113, 436), 52), (62, (-522, 501), (-528, 570), (-494, 630), (-430, 630), 63), (66, 58), (58, 67))
CORNERS = (12, 18, 50, 51, 58, 73, 74)       # poles with a second arm for a line that leaves at an angle
END = 3                                      # where the line ends, by the orange house
TURNED = (0, 3, 38, 44, 45, 49, 52)          # poles whose arm would stand askew to their wires
FEEDS = (3, 4, 27, 34, 36, 46, 68, (113, 436), (222, 25))   # poles with a transformer
PLAIN, TRANSFORMER, CORNER, DEAD = (0, 1, 3), 2, 4, 5       # the files' places among pole_1 to pole_6
# The cables: from a pole or a yard pole to a yard pole, to a mast on a wall or to a wall itself: (building's kind, its place among them, x, height, z in its own frame, the mast's size or None).
YARD = ((-316, 300), (-268, -352), (-639, -198), (-650, -76))
DROPS = ((46, ("Barn", 0, -5.2, 6.3, -5.62, 1)), (4, ("Barn", 1, 2.6, 6.3, -5.62, 1)), (3, ("House", 1, -4.2, 5.0, 4.62, 0)), ((113, 436), ("Shop", 0, 5.5, 5.0, 5.08, 0)), (68, YARD[0]), (27, YARD[1]), (34, YARD[2]), (36, YARD[3]),
         (YARD[0], ("House", 0, 0.0, 5.0, -4.6, 0)), (YARD[1], ("Barn", 2, -4.5, 6.3, 6.15, 1)), (YARD[2], ("House", 2, -4.35, 5.0, 4.62, 0)), (YARD[3], ("House", 3, -5.6, 5.0, 1.5, 0)))
# The farms' lights, on what stands there already: a pole and the way the arm points (degrees), or a wall as above.
LAMPS = ((3, 95.0), (YARD[0], 200.0), (YARD[1], 215.0), (YARD[2], 160.0), (YARD[3], 170.0), ("Barn", 0, 3.4, -5.55), ("Barn", 1, -3.6, -5.54))


def frame(yaw):
    """A mesh's own x and z axes on the ground, (x east, z south) each."""
    c, s = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
    return np.array([c, s]), np.array([-s, c])


def lay(source, out, height, road):
    """Writes the tables; returns how many rows each has, and the spans for a look at them. height, road: the drawn ground and the metres to the asphalt's edge at a point."""
    rng = np.random.default_rng(9701)
    entries = json.load(open(os.path.join(source, "track.json")))["instanced"]
    world = json.load(open(os.path.join(source, "World", "Data", "world.json")))
    spots = [(t[9], t[11], math.degrees(math.atan2(t[2], t[0]))) for e in entries if e["group"] == "PowerLines" for t in e["transforms"]]
    walls = {}
    for p in world["props"]:
        walls.setdefault(p["kind"], []).append((p["position"][0], -p["position"][2], p["position"][1], p["yaw"]))
    place = lambda key: np.array(spots[key][:2] if isinstance(key, int) else key, float)
    spans = [(i, i + 1) for i in range(len(spots) - 1) if i not in GONE and i + 1 not in GONE and np.linalg.norm(place(i + 1) - place(i)) <= LONGEST]
    old = len(spans)
    spans += [(a, b) for chain in LINKS for a, b in zip(chain, chain[1:])]
    beside = {}
    for a, b in spans:
        beside.setdefault(a, []).append(b)
        beside.setdefault(b, []).append(a)
    ways = {k: [(place(n) - place(k)) / np.linalg.norm(place(n) - place(k)) for n in v] for k, v in beside.items()}
    yaws = {}
    for k in beside:
        if isinstance(k, int) and k not in TURNED:
            yaws[k] = spots[k][2]
        else:                                                    # square to its wires, or halfway between them
            d = ways[k][0] if len(ways[k]) == 1 else ways[k][-1] - ways[k][0]
            yaws[k] = math.degrees(math.atan2(d[1], d[0]))

    def holds(key, way):
        """Where a pole holds the three conductors that leave it one way."""
        x, z = frame(yaws[key])
        base = height(*place(key))
        if key == END:
            local = [(0.52, WIRE - 0.32, k * ACROSS) for k in (-1, 0, 1)]
        elif key in CORNERS and abs(way @ x) < math.cos(math.radians(50.0)):
            local = [(SHAFT + k * ACROSS, WIRE - SECOND, SHAFT) for k in (-1, 0, 1)]
        else:
            local = [(0.0, WIRE, k * ACROSS) for k in (-1, 0, 1)]
        return [np.array([*(place(key) + x * a + z * c), base + y]) for a, y, c in local]

    def hang(a, b, sag, count=16):
        """The pieces of a line between two points (x, z south, height), hanging sag metres at its middle."""
        f = np.linspace(0.0, 1.0, count + 1)[:, None]
        p = np.asarray(a) + (np.asarray(b) - a) * f
        p[:, 2] -= (4.0 * sag * f * (1.0 - f))[:, 0]
        return [(u[0], u[2], u[1], v[0], v[2], v[1]) for u, v in zip(p, p[1:])]
    wires, told = [], []
    for a, b in spans:
        way = place(b) - place(a)
        length = np.linalg.norm(way)
        way = way / length
        off = np.array([-way[1], way[0]])
        one, two = (sorted(holds(k, w), key=lambda p: float(p[:2] @ off)) for k, w in ((a, way), (b, -way)))       # in their order across the line, so that no two cross
        # A line is strung to one pull: a long span hangs deeper, by its length squared, and no three conductors have stretched alike.
        sag = min(0.9 * (length / 57.0) ** 2, 2.3)
        for p, q in zip(one, two):
            wires += hang(p, q, sag * rng.normal(1.0, 0.07))
        told.append((a, b, length, sag))

    # What each pole is.
    row = lambda key, yaw, variant, count, y=None: (*place(key)[:1], height(*place(key)) if y is None else y, *place(key)[1:], yaw, 1.0, 0.0, 0.0, 0.5, (variant + 0.5) / count)
    kinds, last = {}, -1
    for k in [i for i in range(len(spots)) if i not in GONE] + [k for k in beside if not isinstance(k, int)]:
        last = kinds[k] = DEAD if k == END else CORNER if k in CORNERS else TRANSFORMER if k in FEEDS else int(rng.choice([c for c in PLAIN if c != last]))
    tables = {"poles": [row(k, yaws[k], v, 6) for k, v in kinds.items() if isinstance(k, int)], "line_poles": [row(k, yaws[k], v, 6) for k, v in kinds.items() if not isinstance(k, int)]}
    turns = {}                                                    # the yard poles face what they feed
    for a, b in DROPS:
        if a in YARD:
            x, z, _, _ = walls[b[0]][b[1]]
            turns[a] = math.degrees(math.atan2(z - a[1], x - a[0]))
    tables["yard_poles"] = [row(k, turns[k], i % 2, 2) for i, k in enumerate(YARD)]

    # The cables, the masts on the walls that take them.
    def shaft(key, towards, y):
        """The skin of a pole's shaft on the side of a point."""
        middle = place(key) if key in YARD else place(key) + frame(yaws[key])[0] * SHAFT
        d = np.asarray(towards, float) - middle
        return np.array([*(middle + d / np.linalg.norm(d) * 0.13), height(*place(key)) + y])

    def on_wall(kind, i, x, z):
        """A point of a building's own frame on the ground, and the yaw that turns a mesh's +z outward there."""
        px, pz, base, yaw = walls[kind][i]
        u, w = frame(yaw)
        turn = 0.0 if abs(z) > 4.0 and z > 0 else 180.0 if abs(z) > 4.0 else 90.0 if x < 0 else -90.0
        return np.array([px, pz]) + u * x + w * z, base, yaw + turn
    service, masts = [], []
    for a, b in DROPS:
        if len(b) == 2:
            q = shaft(b, place(a), 7.2)
        else:
            kind, i, x, y, z, size = b
            at, base, yaw = on_wall(kind, i, x, z)
            ground = height(*at)
            masts.append((at[0], ground, at[1], yaw, 1.0, 0.0, 0.0, 0.5, (size + 0.5) / 2.0))
            q = np.array([*(at + frame(yaw)[1] * 0.05), ground + y])
        p = shaft(a, q[:2], 8.75 if a in (46, 68) else 7.35)      # these two cross a road
        length = float(np.linalg.norm(q - p))
        service += hang(p, q, 0.012 * length + 0.10, 12)
        told.append((a, b, length, 0.012 * length + 0.10))
    # The gantry's lamps over the fork have their own feed, high above the ramp.
    x, z, y, _ = walls["Signpost"][0]
    q = np.array([x, z + 6.45, y + 5.9])
    p = shaft((222, 25), q[:2], 8.3)
    service += hang(p, q, 0.35, 12)
    told.append(((222, 25), ("Signpost", 0), float(np.linalg.norm(q - p)), 0.35))
    tables["service_mast"] = masts

    # Guy wires where the pulls of a pole's wires do not cancel: at the end and at the sharper corners, to an anchor on the far side.
    guys, anchors = [], []
    for k, w in ways.items():
        pull = np.sum(w, 0)
        if np.linalg.norm(pull) < 0.55:
            continue
        away = -pull / np.linalg.norm(pull)
        middle = place(k) + frame(yaws[k])[0] * SHAFT
        base = height(*place(k))
        far = 6.3
        for _ in range(8):                                        # the anchor's rod has one slope (guy_anchor.glb): the ground's fall decides how far out it stands
            foot = middle + away * far
            far = (base + 8.95 - height(*foot)) / math.tan(math.radians(55.0))
        if road(*foot) < 7.0:
            continue
        anchors.append((foot[0], height(*foot), foot[1], math.degrees(math.atan2(-away[1], -away[0])), 1.0, 0.0, 0.0, 0.5, 0.5))
        top = np.array([*(middle + away * 0.115), base + 8.95])
        d = np.array([*(-away), math.tan(math.radians(55.0))])
        guys += hang(np.array([*foot, height(*foot)]) + d * 0.18, top, 0.02, 4)
        told.append((k, "guy", far, float(np.linalg.norm(pull))))
    tables["guy_anchor"] = anchors
    # The farms' lights: the pipe's plate against the wood.
    lamps = []
    for entry in LAMPS:
        if isinstance(entry[0], str):
            at, base, yaw = on_wall(*entry)
            lamps.append((at[0], height(*at), at[1], yaw, 1.0, 0.0, 0.0, 0.5, 0.5))
        else:
            key, towards = entry
            d = frame(towards)[0]
            at = place(key) + d * 0.10 if key in YARD else place(key) + frame(yaws[key])[0] * SHAFT + d * 0.12
            lamps.append((at[0], height(*place(key)), at[1], towards - 90.0, 1.0, 0.0, 0.0, 0.5, 0.5))
    tables["yard_lamp"] = lamps
    for name, rows in tables.items():
        np.array(rows, np.float32).reshape(-1, 9).tofile(os.path.join(out, f"{name}.f32"))
    lines = {"wires": wires, "wires_service": service, "wires_guy": guys}
    for name, rows in lines.items():
        np.array(rows, np.float32).reshape(-1, 6).tofile(os.path.join(out, f"{name}.f32"))
    ends = [k for k, v in beside.items() if len(v) == 1]
    print(f"power line: {len(kinds)} poles, {old} spans of the export's and {len(spans) - old} new ones, ends at {ends}, {len(anchors)} guys, {len(DROPS) + 1} cables")
    return {k: len(v) for k, v in {**tables, **lines}.items()}, told


if __name__ == "__main__":
    folder = sys.argv[1]
    where = sys.argv[2] if len(sys.argv) > 2 else os.path.join(folder, "World", "Scatter")
    ground = np.load(os.path.join(folder, "World", "Terrain", "heights.npz"))["drawn"]
    half = (ground.shape[0] - 1) // 2

    def drawn(x, z):
        i, j = min(max(x + half, 0.0), 2 * half - 1e-3), min(max(z + half, 0.0), 2 * half - 1e-3)
        a, b = int(i), int(j)
        u, v = i - a, j - b
        return float((ground[b, a] * (1 - u) + ground[b, a + 1] * u) * (1 - v) + (ground[b + 1, a] * (1 - u) + ground[b + 1, a + 1] * u) * v)
    asphalt = np.load(os.path.join(folder, "World", "Plan", "plan.npz"))["road"]
    counts, spans = lay(folder, where, drawn, lambda x, z: float(asphalt[int(round(z + 1100)), int(round(x + 1100))]))
    for a, b, length, more in spans:
        print(f"{str(a):>12} - {str(b):<44} {length:6.1f} m  {more:.2f}")
    print(counts)
