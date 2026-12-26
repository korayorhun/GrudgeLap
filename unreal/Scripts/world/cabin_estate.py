"""The estate's cabin (Renault 12 with the first dashboard: three round instruments in tubes, a ribbed pad, a bright strip): the old model's shapes, which are good, with surfaces, plus what it lacks
(dials, needles, chrome rings, switches, heater levers, mirror, visors, the darkness behind the grille). Black dash, light perforated lining, tan vinyl on doors and seats, black window frames.

blender --background --factory-startup --python cabin_estate.py [-- quick]     (quick: no occlusion)"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cabin_lib import *  # noqa: E402,F403
from cabin_old import Old, flat_map, outer, parts_by, pick, said, smooth_box, thin, two_sided  # noqa: E402
from cabin_tuck import tuck  # noqa: E402

QUICK = "quick" in sys.argv
car = start("estate")
old = Old(car)                                                            # its parts by number: work/whole.txt


def right_way_round():
    """Several of the old model's parts are inside out (it was drawn from both sides). Rays from the seats and round the cabin tell of each part which side is looked at; the wrong ones are turned."""
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    inner = np.flatnonzero(~np.isin(old.mat, ["GLP_Paint", "GLP_Glass"]))
    keep = np.isin(old.comp, inner)
    T, comp = old.T[keep], old.comp[keep]
    tree = BVHTree.FromPolygons(old.V.tolist(), T.tolist())
    k = np.arange(5000) + 0.5
    z, a = 1 - 2 * k / len(k), k * 2.399963
    ways = np.stack([np.sqrt(1 - z * z) * np.cos(a), np.sqrt(1 - z * z) * np.sin(a), z], 1).tolist()
    front, back = np.zeros(len(old.count)), np.zeros(len(old.count))
    for o in ((-0.37, -0.30, 0.45), (0.37, -0.30, 0.45), (0, -0.1, 0.30), (0, 0.15, 0.40), (-0.30, 0.05, -0.05), (0.33, 0.10, -0.05), (-0.42, 0.33, -0.10), (0.0, -0.62, 0.35), (0.4, -0.62, 0.1), (-0.4, -0.62, 0.1), (0, 0.1, 0.0)):
        for w in ways:
            p, n, i, _ = tree.ray_cast(Vector(o), Vector(w))
            if i is not None:
                (front if n.dot(Vector(w)) < 0 else back)[comp[i]] += 1
    seen = front + back
    turn = np.flatnonzero((back > front) & (seen > 0))
    hit = np.isin(old.comp, turn)
    old.T[hit] = old.T[hit][:, ::-1]
    log("inside out in the old model, turned:", turn.tolist())
    log("both ways round:", [(int(c), round(float(min(front[c], back[c]) / seen[c]), 2)) for c in np.flatnonzero(seen > 40) if 0.04 < min(front[c], back[c]) / seen[c]])


right_way_round()
car.drop(node="^Object_(25|26|27|28|29|31|33|35|36|37|38|39|40|41|42|43|45|47)$")
car.drop(node="^Object_(19|46)$", material="GLP_Lining", low=(-1, -1.6, 0.19), high=(1, 0.52, 0.8))   # the window frames' inner sides and the lining's ends; not the cowl's slots

# The seat: 6 cm further back than the old model's, so that the windscreen's upper edge and the whole of the dials stand in one picture.
car.seat(eye=(-0.37, -0.36, 0.45), fov=52, drop=0.4)
car.looks["GLP_Paint"] = {"albedo": np.array([0.00412655, 0.0732203, 0.295691]), "rough": 0.0, "metal": 0.228346, "extras": {"surface": "plain"}}   # the body's own paint, as in the old model: the game gives it the colour that the player picks
car.looks["GLP_WingGlass"] = {"albedo": np.array([0.80, 0.81, 0.82]), "rough": 0.03, "metal": 1.0, "extras": {"surface": "plain"}}   # car_mirrors.py finds the wing mirror's glass by this name

TAN, TAN2 = (0.330, 0.190, 0.096), (0.300, 0.168, 0.082)
car.material("C_Pad", "vinyl", 0.032, rough=1.05)
car.material("C_Roll", "vinyl", 0.031, rough=0.98)
car.material("C_Grille", "plastic_fine", 0.032, rough=1.05, bump=0.6)
car.material("C_Shroud", "plastic_fine", 0.033, rough=1.05, bump=0.7)
car.material("C_Small", "plastic_fine", 0.033, rough=0.92, bump=0.4)
car.material("C_Wheel", "plastic_coarse", 0.031, rough=0.70, bump=0.55, specular=0.50, lean=0.55, sheen=1.30)     # bare hard plastic that hands have polished
car.material("C_Alu", "metal_brushed", (0.50, 0.50, 0.485), rough=1.35, metal=0.45, bump=0.4)      # satin, half paint: bare metal mirrors the dark cabin and reads black
car.material("C_Seat", "vinyl", TAN, rough=0.95)
car.material("C_Card", "vinyl", TAN2, rough=1.0)
car.material("C_Lining", "lining_vinyl", (0.60, 0.56, 0.48))
car.material("C_Visor", "vinyl", (0.56, 0.52, 0.44))
car.material("C_Frame", "plastic_fine", 0.031, rough=0.70, bump=0.15)                               # the window frames from inside: satin black, because the player may paint the car in any colour (glossy they mirrored a blue streak)
car.material("C_Carpet", "carpet", (0.070, 0.047, 0.032))
car.material("C_White", "plastic_fine", (0.62, 0.60, 0.53), rough=0.8, bump=0.2)
car.material("C_Gloss", "gloss_black", 0.030)


_add = car.add
def add(node, geo, size=0.015, angle=42.0):
    """car.add with the fineness of each piece its own (the library takes a node's finest for all of it); says what a dear piece costs."""
    geo = geo.sound().split(size)
    if len(geo.T) > 12000:
        log(f"  {node} {geo.names[:3]}: {len(geo.T)} triangles")
    _add(node, geo, 1.0, angle)
car.add = add


def take(*numbers, mat, tris=None, shift=0.0, turn=0.0, where=None):
    """Old parts with the box map; every piece its own cut of the tile."""
    g = old.part(*numbers, mat=mat, where=where)
    if tris:
        g = thin(g, tris)
    return smooth_box(g, turn).shift_uv(0.137 * shift, 0.081 * shift)


# --- the dashboard: grille, pad and roll, bright strip ------------------------------------------------------------------------------------------------------------------------
def dash():
    pad_, roll = parts_by(take(103, mat="C_Pad", tris=74000), lambda M, N: M[:, 2] > 0.1495)
    pad_ = pad_.map(lambda P: np.stack([P[:, 0].clip(-0.631, 0.631), P[:, 1], P[:, 2]], 1))             # the shelf's right end stood 9 mm in the door
    car.add("Cabin_Dash", pad_ + roll.of("C_Roll").shift_uv(0.11, 0.05))
    car.add("Cabin_Dash", take(99, mat="C_Grille", tris=52000))
    car.add("Cabin_Dash", two_sided(take(107, mat="C_Shroud", shift=1)), 0.035)
    # Behind the grille's slots and under the pad: darkness.
    for a, b in (((0.474, 0.236), (0.482, 0.311)), ((0.360, 0.247), (0.474, 0.240))):
        x = np.linspace(-0.632, 0.634, 30) if a[1] < 0.24 else np.linspace(-0.600, 0.050, 16)              # the upper one only under the hood: at the shelf's ends it stood out
        car.add("Cabin_Dash", strip([np.stack([x, 0 * x + p[0], 0 * x + p[1]], 1) for p in (a, b)], mat="C_Dark").flip().aged(0, 0), 0.05)
        car.add("Cabin_Dash", strip([np.stack([x, 0 * x + p[0] + 0.001, 0 * x + p[1] - 0.001], 1) for p in (a, b)], mat="C_Dark").aged(0, 0), 0.05)
    # The strip: the old one's outline; openings for the levers, the lighter and three switches.
    S = frame((0, 0.3478, 0), (0, -1, 0))
    o = loop3(1)[:, [0, 2]]
    o = evenly(o, 0.006, True)
    o = o if area2(o) > 0 else o[::-1]
    skin = Plane(S, [wave(0.00025, 0.10, 4)])
    switch = lambda sign, tint=None: rocker(0.021, 0.029, 7, 0.0032, mat="C_Small", legend=icon(sign, 0.0068) if tint is None else icon(sign, 0.0068).tint(*tint))
    placed = [(switch("lamp"), -0.578, 0.1960), (switch("rear"), -0.546, 0.1960), (switch("hazard", (1.0, 0.10, 0.05)), -0.514, 0.1960), (heater(), -0.0175, 0.1745), (lighter(), 0.0155, 0.2190)]
    holes, things = fit(skin, placed)
    made = panel(skin, o, holes, 0.0004, 0.003, 0.012, mat="C_Alu")
    # Two thin black lines run round the strip, as printed on the real one.
    inner = offset(evenly(o, 0.012, True), -0.0052)
    car.add("Cabin_Dash", made + things + ribbon(inner, 0.0009, True).tint(0.02).move(z=0.0005).at(S) if len(inner) else made + things)


def loop3(c):
    """The longest open border of an old part, in the car."""
    t = old.T[old.comp == c]
    e = np.vstack([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]])
    _, i, n = np.unique(np.sort(e, 1), axis=0, return_index=True, return_counts=True)
    b = dict(e[i[n == 1]].tolist())
    best = []
    while b:
        a, q = b.popitem()
        L = [a]
        while q != a and q in b:
            L.append(q)
            q = b.pop(q)
        best = max(best, L, key=len)
    return old.V[best]


def heater():
    """Two levers in a black plate with a bright edge: heat above (blue to red), the air's way below."""
    w, h = 0.099, 0.0315
    plate_ = panel(FLAT, box2(w - 0.003, h - 0.003, 0.0018), [Hole(moved2(box2(0.080, 0.0032, 0.0014), 0, y), 0.006, 0.0004, "C_Dark") for y in (0.0068, -0.0068)], 0.0005, 0.003, 0.012, mat="C_Small").move(z=0.0016)
    edge = sweep(np.c_[dense(rounded([(-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)], 0.0028), 0.01, True), np.zeros(1) + 0.0008][:, :3] if False else
                 np.c_[box2(w - 0.0012, h - 0.0012, 0.0026), np.full(len(box2(w - 0.0012, h - 0.0012, 0.0026)), 0.0009)], box2(0.0018, 0.0026, 0.0006, 3), closed=True, mat="C_Chrome")
    knobs = [block(0.0085, 0.0100, 0.0085, 0.0016, 0.0010, dish=0.0006, step=0.002, mat="C_Small").move(x, y, 0.0012) + block(0.0010, 0.0080, 0.0002, 0.0003, 0.0001, mat="C_Legend").move(x, y, 0.0091) for x, y in ((-0.0005, 0.0068), (0.0385, -0.0068))]
    wedge = [sheet2(np.array([(x0, 0.0110), (x1, 0.0110 + (0 if x0 > 0 else -0.0004)), (x1, 0.0126), (x0, 0.0126)]), z=0.0017).tint(*c) for x0, x1, c in ((-0.038, -0.006, (0.05, 0.16, 0.75)), (0.006, 0.038, (0.95, 0.06, 0.03)))]
    marks = [icon("fan", 0.0042).move(0.0435, 0.0002, 0.0016), icon("screen", 0.0040).move(-0.0435, -0.0068, 0.0016), text("0", 0.0026).move(-0.030, -0.0122, 0.0016), text("1", 0.0026).move(0, -0.0122, 0.0016), text("2", 0.0026).move(0.030, -0.0122, 0.0016)]
    return Fitting(Geo.join([plate_, edge, *knobs, *wedge, *marks]), box2(w - 0.004, h - 0.004, 0.002))


def lighter():
    ring = lathe(bent([(0.0118, -0.002), (0.0118, 0.0012), (0.0106, 0.0026), (0.0092, 0.0018), (0.0090, -0.004)], 0.0006, 3), 72, mat="C_Chrome")
    cap = knob(0.0082, 0.0085, 0, mark=None, edge=0.0014, mat="C_Small").geo
    return Fitting(ring + cap + icon("lamp", 0.0050).move(z=0.0086), circle(0.0112, 64))


# --- the instruments ------------------------------------------------------------------------------------------------------------------------------------------------------------
D = frame((-0.2845, 0.3060, 0.1885), (0, -1, 0))                          # 12 mm further out in their tubes than the old ones, and the tubes' upper lips cut back: the eyes look down on them
APART, R = 0.1070, 0.0412
SPEED, REVS = swing(0, 200, -118, 136), swing(0, 8, -122, 126)
VOLTS, WATER, FUEL = swing(11, 16, -118, -48), swing(50, 120, 112, 38), swing(0, 1, 218, 142)


def dials():
    CREAM, DIM, BACK = "#ece7d6", "#cfc9b8", "#141416"
    d = Picture(car, "dials", 0.320, 0.100, 4096, "#0d0d0e", 0.22, 0.004)
    for k in (-1, 0, 1):
        d.disc(k * APART, 0, R + 0.002, BACK)
    x, font = -APART, "bahnschrift"
    d.ticks(x, 0, 0.0350, 0.0402, SPEED(np.arange(0, 201, 20)), 0.00105, CREAM).ticks(x, 0, 0.0375, 0.0402, SPEED(np.arange(10, 200, 20)), 0.00085, CREAM)
    d.figures(x, 0, 0.0288, range(0, 201, 20), SPEED, 0.0060, CREAM, font, squeeze=0.80)
    d.shape(moved2(box2(0.0300, 0.0062, 0.0006), x, 0.0098), "#060607").shape(moved2(box2(0.0200, 0.0056, 0.0006), x, -0.0165), "#060607")
    d.words("km/h", x, -0.0098, 0.0026, CREAM, font)
    d.icon("hazard", x - 0.0130, -0.0290, 0.0040, DIM).icon("left", x - 0.0030, -0.0318, 0.0030, DIM).icon("right", x + 0.0030, -0.0318, 0.0030, DIM).icon("brake", x + 0.0130, -0.0290, 0.0040, DIM)
    d.ticks(0, 0, 0.0350, 0.0402, REVS(np.arange(0, 9, 1)), 0.00105, CREAM).ticks(0, 0, 0.0378, 0.0402, REVS(np.arange(0, 8.01, 0.2)), 0.00050, CREAM).ticks(0, 0, 0.0365, 0.0402, REVS(np.arange(0.5, 8, 1)), 0.00075, CREAM)
    d.arc(0, 0, 0.0389, REVS(5.6), REVS(6.0), 0.0026, "#d9a417").arc(0, 0, 0.0389, REVS(6.0), REVS(8.0), 0.0026, "#b3261c")
    d.figures(0, 0, 0.0288, [10 * v for v in range(0, 9)], lambda v: REVS(np.asarray(v) / 10), 0.0060, CREAM, font, squeeze=0.80)
    d.words("x100", 0, -0.0200, 0.0024, CREAM, font).words("ELECTRONIC", 0, 0.0125, 0.0014, DIM, "arial").words("JAEGER", 0, -0.0305, 0.0018, DIM, "arialbd", spacing=0.0002)
    x = APART
    d.arc(x, 0, 0.0385, VOLTS(11), VOLTS(12.2), 0.0030, "#b3261c").arc(x, 0, 0.0385, VOLTS(12.2), VOLTS(14.9), 0.0012, CREAM).arc(x, 0, 0.0385, VOLTS(14.9), VOLTS(16), 0.0030, "#b3261c")
    d.arc(x, 0, 0.0385, WATER(108), WATER(50), 0.0012, CREAM).arc(x, 0, 0.0385, WATER(120), WATER(108), 0.0030, "#b3261c")
    d.arc(x, 0, 0.0385, FUEL(1), FUEL(0), 0.0012, CREAM).arc(x, 0, 0.0385, FUEL(0.12), FUEL(0), 0.0030, "#b3261c")
    d.ticks(x, 0, 0.0355, 0.0400, [*VOLTS(np.array([11, 13.5, 16])), *WATER(np.array([50, 85, 120])), *FUEL(np.array([0, 0.5, 1.0]))], 0.0008, CREAM)
    d.icon("battery", x - 0.0235, 0.0012, 0.0050, CREAM).icon("temp", x + 0.0235, 0.0050, 0.0058, CREAM).icon("fuel", x, -0.0235, 0.0056, CREAM)
    d.icon("oil", x, 0.0265, 0.0050, "#d8553f").icon("beam", x + 0.0262, -0.0180, 0.0044, "#5b84d8").icon("lamp", x - 0.0262, -0.0180, 0.0044, "#59a767")
    d.words("0", x - 0.0165, -0.0300, 0.0022, CREAM, font).words("1", x + 0.0165, -0.0300, 0.0022, CREAM, font)
    d.done(lit=0.85)
    ring = lathe(bent([(0.0442, -0.001), (0.0442, 0.0026), (0.0432, 0.0042), (0.0418, 0.0030), (0.0407, 0.0004)], 0.0009, 4), 128, mat="C_Chrome")
    car.add("Cabin_Dash", Geo.join([d.face(circle(0.0420, 96, k * APART, 0)) + ring.move(x=k * APART) for k in (-1, 0, 1)]).at(D), 0.02)
    cap = lathe(bent([(0.0162, 0.0004), (0.0162, 0.0050), (0.0140, 0.0060), (0.0, 0.0062)], 0.0010, 4), 72, mat="C_Small").aged(0.3, 0)
    car.add("Cabin_Dash", cap.at(shifted(D, APART, 0)))
    def shorter(P):
        front = np.clip((0.351 - P[:, 1]) / 0.078, 0, 1)
        return P + np.stack([0 * front, front * 0.017 * np.clip((P[:, 2] - 0.143) / 0.091, 0, 1), 0 * front], 1)
    for k, n in enumerate((113, 115, 118)):
        car.add("Cabin_Dash", take(n, mat="C_Shroud", shift=k + 2).map(shorter))
    car.material("C_Hand", "plastic_fine", (0.72, 0.70, 0.62), rough=0.8, bump=0.0, lit=(0.5, 0.5, 0.5))
    hand = needle(0.0335, 0.0130, 0.0026, 0.0014, 0.0010, 0.0060, 0.0040, 0.0030, mat="C_Hand", hub_mat="C_Small")
    small = needle(0.0345, 0.0, 0.0018, 0.0012, 0.0008, 0.0, 0.0, 0.0024, mat="C_Hand")
    car.needle("speed_kmh", shifted(D, -APART, 0), hand, table(SPEED, 0, 200))
    car.needle("rpm", D, hand, table(REVS, 0, 8))
    for name, scale, ends in (("volts", VOLTS, (11, 16)), ("water", WATER, (50, 120)), ("fuel", FUEL, (0, 1))):
        car.needle(name, shifted(D, APART, 0), small, table(scale, *ends))
    # Five figures, as on the real one: the game's picture has a sixth in front and light tenths behind, which this quad leaves out.
    u, w, h = (1 / 7, 6 / 7), 0.0200, 0.0040
    five = Geo([(-w / 2, -h / 2, 0), (w / 2, -h / 2, 0), (w / 2, h / 2, 0), (-w / 2, h / 2, 0)], [(0, 1, 2), (0, 2, 3)], [(u[0], 1), (u[1], 1), (u[1], 0), (u[0], 0)], "C_Live").aged(0, 0)
    car._single("Live_odo", shifted(D, -APART, 0.0098, 0.0003), five, False, size=1.0)
    car.pictures["odo"] = "white"
    car.live("trip", shifted(D, -APART, -0.0165, 0.0003), 0.0176, 0.0044, "white")
    car.sees({"speed": (shifted(D, -APART, 0), 0.040), "revs": (D, 0.040), "small": (shifted(D, APART, 0), 0.040)})


# --- wheel and column -------------------------------------------------------------------------------------------------------------------------------------------------------------
def column():
    g = thin(old.part(108, mat="C_Wheel"), 42000)
    # The rim's own plane: its middle is the hub, its normal the column's axis.
    c, n = np.array([-0.3625, 0.1375, 0.1845]), unit(np.array([0, -0.743, 0.669]))
    for _ in range(6):
        q = g.P - c
        flat = q - (q @ n)[:, None] * n
        rim_ = g.P[np.linalg.norm(flat, axis=1) > 0.168]
        c = 0.5 * (rim_.min(0) + rim_.max(0))
        n = np.linalg.svd(rim_ - rim_.mean(0), full_matrices=False)[2][2]
        n = n if n[1] < 0 else -n
    home = frame(c, n, (0, 0, 1))
    W = home.copy()
    W[:3, 3] += (0, -0.030, -0.008)                                       # 3 cm nearer to the driver, its pad just under the dials
    log(f"wheel: middle {c.round(4).tolist()}, axis {n.round(3).tolist()}, over the horizon {math.degrees(math.asin(n[2])):.1f} deg")
    g = Geo(into(home, g.P), g.T, mat="C_Wheel")
    a = np.arctan2(g.P[:, 1], g.P[:, 0])
    r = np.hypot(g.P[:, 0], g.P[:, 1])
    g = smooth_box(g)
    for deg in (20, 160, 60, 120):
        g = g.worn((0.170 * math.cos(math.radians(deg)), 0.170 * math.sin(math.radians(deg)), 0.012), 0.050, 0.8)
    near_ = np.hypot(g.P[:, 0], g.P[:, 1]) < 0.012
    top = float(g.P[near_, 2].max())
    log(f"wheel: the pad's skin {top:.4f} over the rim's plane, rim's radius {r.max():.4f}")
    # The maker's lozenge: two folded bands of satin metal, plain.
    out_, in_ = np.array([(0, -0.0150), (0.0092, 0), (0, 0.0150), (-0.0092, 0)]), np.array([(0, -0.0092), (0.0053, 0), (0, 0.0092), (-0.0053, 0)])
    badge = plate(out_, 0.0016, 0.0003, [in_], 0.004, mat="C_Steel").move(z=top + 0.0013)
    car.steering(W, g + badge)
    car.add("Cabin_Dash", lathe(bent([(0.040, -0.10), (0.040, -0.030), (0.036, -0.024), (0.0, -0.024)], 0.003), 64, mat="C_Shroud").at(W))
    car.add("Cabin_Dash", take(111, mat="C_Shroud", tris=9000, shift=6), 0.025)
    car.add("Cabin_Dash", take(8, mat="C_Chrome"))
    # Stalks: the old ones' ways, with grips.
    for n_, sign in ((109, "lamp"), (117, "wiper")):
        P = old.part(n_).P
        s = -1 if n_ == 109 else 1
        a0, a1 = P[np.argmin(P[:, 0] * s)], P[np.argmax(P[:, 0] * s)]
        p, q = into(W, a0), into(home, a1)                                  # their ends come along with the wheel
        q = q + (q - p) * 0.12
        path = [tuple(p + (q - p) * t + np.array([0, 0, 0.010 * math.sin(math.pi * t)])) for t in (0.0, 0.25, 0.5, 0.75, 1.0)]
        car.add("Cabin_Dash", stalk(path, 0.0032, 0.040, 0.0062, 0.8, mat="C_Small", grip="C_Small", legend=icon(sign, 0.0050)).at(W))


# --- doors ------------------------------------------------------------------------------------------------------------------------------------------------------------------------
def wing_mirror():
    """The real car's small chromed one, on the driver's door: the only part of this file that is seen from outside."""
    at = np.array([-0.786, 0.222, 0.304])
    M = frame(at, unit(car.eye - at) * 0.85 + unit((0, -1, 0.02)))
    body, glass = mirror(box2(0.124, 0.080, 0.022, 9), 0.030, 0.0038, 0.0016, mat="C_Chrome")
    dome = sheet2(glass, mat="GLP_WingGlass").split(0.008)
    dome = dome.map(lambda P: P + np.stack([0 * P[:, 0], 0 * P[:, 0], 0.0002 - (P[:, 0] ** 2 + P[:, 1] ** 2) / 2.4], 1)).aged(0, 0)
    foot = np.array(car.shell.ray((-0.95, 0.262, 0.60), (0.24, 0, -0.36), "paint", True)[1])
    seat_ = frame(foot, (-0.55, 0.05, 0.83), (0, 1, 0))
    back = at - M[:3, 2] * 0.026 - M[:3, 1] * 0.012
    way = spline(np.array([foot + seat_[:3, 2] * 0.002, foot + seat_[:3, 2] * 0.022, 0.5 * (foot + back) + (-0.006, 0.004, 0.004), back]), 0.004)
    stem = pipe(way, 0.0058, 18, mat="C_Chrome")
    rose = lathe(bent([(0.0190, -0.004), (0.0190, 0.0030), (0.0120, 0.0065), (0.0062, 0.0090)], 0.002, 4), 48, mat="C_Chrome").at(seat_)
    car.add("Body_Mirror", (body + dome).at(M) + stem + rose, 0.02)
    log(f"wing mirror: foot {foot.round(3).tolist()}, {np.linalg.norm(at - foot) * 100:.1f} cm over it; glass {area2(glass) * 1e4:.0f} cm2")


def shut_off(rows, out):
    """A dark sheet of a few triangles that looks along `out` only: it stops the sun, and nobody sees it from inside."""
    g = strip([np.asarray(r, float) for r in rows], mat="C_Dark").aged(0, 0)
    return g if (g.normals()[2].reshape(-1, 3) @ np.asarray(out, float)).mean() > 0 else g.flip()


def joint(s):
    """Beside the dash's end, between the door and the wing: a dark sheet 4 mm inside the wing's skin, for the eye and for the sun. The skin's painted inside showed there, and a slit of the road."""
    y, rows = np.linspace(0.396, 0.540, 10), []
    over = [car.shell.ray((s * 0.640, b, 0.95), (0, 0, -1), "paint", True) for b in y]
    top = np.array([min(0.303, h[1][2] - 0.012) if h is not None else 0.270 for h in over])                 # in front of the pillar the wing's top is lower
    for t in np.linspace(0, 1, 6):
        z = 0.200 + t * (top - 0.200)
        hits = [car.shell.ray((s * 0.600, b, c), (s, 0, 0), "paint", True) for b, c in zip(y, z)]
        x = np.array([h[0] if h is not None and h[0] < 0.112 else np.nan for h in hits])
        rows.append(np.stack([s * (0.596 + np.interp(y, y[~np.isnan(x)], x[~np.isnan(x)])), y, z], 1))
        log(f"  joint {s:+d}: z {z[0]:.3f} to {z[-1]:.3f}, |x| {np.abs(rows[-1][:, 0]).round(3).tolist()}, {int(np.isnan(x).sum())} bridged")
    return shut_off(rows, (-s, 0, 0)) + shut_off([r + (s * 0.001, 0, 0) for r in rows], (s, 0, 0))


def doors():
    for side, card, rear, arms, handles, knobs, cranks, dots, frames, posts in (
            ("Cabin_Door_L", 92, 91, (95, 94), (97, 96), (105, 104), (102, 101), (162, 161), (30, 26, 28, 32, 27), (29,)),
            ("Cabin_Door_R", 142, 141, (136, 135), (144, 143), (138, 137), (140, 139), (164, 163), (74, 75, 77, 78, 79), (76,))):
        car.add(side, take(card, mat="C_Card", tris=40000, shift=3 if side[-1] == "L" else 7), 0.024)
        car.add(side, take(rear, mat="C_Card", tris=12000, shift=4), 0.07)
        # Against the sun, which falls through the card's back from the window's slot and the door's front joint: its upper edge's other side, a sheet behind it, one behind the kick panel.
        top = lambda c, n: outer(parts_by(old.part(c), lambda M, N: M[:, 2] > 0.168)[0], n, 0.002)
        wall = lambda x, *yz: shut_off([[(x, y, z) for y, z in ((yz[0], yz[2]), (yz[1], yz[2]))], [(x, y, z) for y, z in ((yz[0], yz[3]), (yz[1], yz[3]))]], (x, 0, 0))
        car.add(side, top(card, 700) + top(rear, 300), 0.2)
        car.add(side, wall(0.676 if side[-1] == "R" else -0.676, -0.46, 0.55, -0.31, 0.213) + wall(0.712 if side[-1] == "R" else -0.712, 0.32, 0.64, -0.285, -0.18), 0.3)
        car.add(side, joint(1 if side[-1] == "R" else -1), 0.3)
        car.add(side, take(*arms, mat="C_Pad", tris=9000, shift=5), 0.02)
        car.add(side, take(*handles, mat="C_Chrome", tris=3600), 0.02)
        car.add(side, take(*knobs, mat="C_Small", tris=3000), 0.02)
        car.add(side, take(*cranks, mat="C_Chrome", tris=4000) + take(*dots, mat="C_Small"), 0.02)
        # The window frames and the middle post: what looks out wears the car's paint and joins its body, what looks in is black.
        out = 1 if side[-1] == "R" else -1
        skin, inner = parts_by(take(*frames, mat="C_Frame") + take(*posts, mat="C_Frame"), lambda M, N: N[:, 0] * out > 0.25)
        # Some of them are the body's own outside too (the post, the rear door's shoulder under its window): a painted copy on the other side, half a millimetre further out.
        A = inner.P[inner.T]
        N = unit(np.cross(A[:, 1] - A[:, 0], A[:, 2] - A[:, 0]))
        bare = np.array([n[0] * out < -0.15 and car.shell.ray(m - n * 0.003, -n, "all", True) is None for m, n in zip(A.mean(1), N)])
        back = pick(inner, bare).flip().map(lambda P: P + (0.0005 * out, 0, 0))
        log(f"  {side}: {len(skin.T)} triangles of the frames look out, {bare.sum()} more are bare outside")
        car.add("Body_Frame" + side[-2:], (skin + back).of("GLP_Paint").aged(0, 0), 0.5)
        car.add(side, inner, 0.03)


# --- seats, console, floor ---------------------------------------------------------------------------------------------------------------------------------------------------------
def seats():
    for k, (n, tris) in enumerate(((93, 15000), (133, 13000), (98, 14000), (134, 14000), (106, 9000), (100, 9000))):
        car.add("Cabin_Seats", take(n, mat="C_Seat", tris=tris, shift=k), 0.03 if k < 4 else 0.07)


def middle():
    body = take(121, mat="C_Pad", shift=9)
    tray, _ = parts_by(body, lambda M, N: (np.abs(M[:, 0]) > 0.058) & (M[:, 1] > 0.205) & (M[:, 1] < 0.335) & (M[:, 2] > -0.262) & (M[:, 2] < -0.165))
    car.add("Cabin_Console", body + take(124, mat="C_Rubber"), 0.03)
    car.add("Cabin_Console", tray.map(lambda P: P - np.stack([np.sign(P[:, 0]) * 0.0015, 0 * P[:, 0], 0 * P[:, 0]], 1)).flip(), 0.03)      # the tray's walls from inside
    car.add("Cabin_Console", flat_map(old.part(2, mat="C_Alu")) + two_sided(take(10, mat="C_Chrome", tris=1500), 0.0004) + take(89, mat="C_Gloss"))
    car.add("Cabin_Console", take(125, mat="C_Rubber", tris=14000))
    rod_, ball_ = parts_by(old.part(127, mat="C_Small"), lambda M, N: M[:, 2] < -0.006)
    car.add("Cabin_Console", smooth_box(rod_).of("C_Chrome") + smooth_box(ball_))
    car.add("Cabin_Console", take(129, 128, 131, mat="C_Small", tris=5000), 0.02)
    car.add("Cabin_Floor", take(146, mat="C_Carpet"), 0.06)
    car.add("Cabin_Floor", take(147, mat="C_Carpet", shift=2), 0.08)
    # Under the bonnet's rear edge, down to the toe board: the old model has no bulkhead there, and the sun came in through the bonnet's joint.
    x = np.linspace(-0.70, 0.70, 29)

    def under(y):
        """A row under the bonnet; at the sides 15 mm under the wings' skin, which falls away there (level, the sheet stood out of both wings)."""
        hits = [[car.shell.ray((a + da, y + db, 0.95), (0, 0, -1), "paint", True) if abs(a) > 0.57 else None for da in (-0.008, 0, 0.008) for db in (-0.008, 0.008)] for a in x]
        return np.stack([x, 0 * x + y, [min(0.226, max((h[1][2] for h in near if h is not None), default=0.241) - 0.015) for near in hits]], 1)
    top = [under(y) for y in np.linspace(0.480, 0.950, 9)]
    rows = lambda low: [r - (0, 0, low) for r in [*top, np.stack([x, 0 * x + 0.950, 0 * x - 0.014], 1)]]
    car.add("Cabin_Floor", shut_off(rows(0), (0, 0.6, 1)) + shut_off(rows(0.002), (0, -0.6, -1)), 0.25)
    car.add("Cabin_Floor", take(110, 114, 119, mat="C_Rubber", tris=9000) + take(112, 116, 120, mat="C_Steel", tris=3000), 0.02)


# --- the roof, the pillars, visors, mirror ---------------------------------------------------------------------------------------------------------------------------------------
def roof():
    car.add("Cabin_Roof", take(0, mat="C_Lining"), 0.03)
    # The door openings' seal: a black bulb over the joint of lining and painted pillar. The lining's border runs from the pillar's foot over the door to the middle pillar.
    P = loop3(0)
    for s_ in (-1, 1):
        Q = P[(P[:, 0] * s_ > 0.60) & (P[:, 1] > -0.462) & (P[:, 1] < 0.478)]
        k = np.argsort(np.where(Q[:, 1] > -0.40, -Q[:, 1], 1.0 + 0.7 - Q[:, 2]))
        Q = Q[k]
        # Both of the pillar's edges are in it: the outer one belongs to the door.
        inner = np.array([np.any((np.abs(Q[:, 1] - q[1]) < 0.03) & (Q[:, 0] * s_ > q[0] * s_ + 0.006) & (np.abs(Q[:, 2] - q[2]) < 0.06)) for q in Q])
        Q = Q[~inner]
        Q = spline(evenly(Q, 0.035), 0.008) + (0.0025 * s_, 0, 0)
        car.add("Cabin_Roof", sweep(Q, circle(0.0052, 10), up=(-s_, 0, 0.3), mat="C_Rubber"), 0.03)
        # Between the grille's end and the door one looked out into the open: black plastic behind the gap.
        x0, x1 = sorted((s_ * 0.605, s_ * 0.672))
        car.add("Cabin_Dash", strip([np.array([(x0, y, z), (x1, y, z)]) for y, z in ((0.476, 0.268), (0.462, 0.190))], mat="C_Grille").aged(0, 0), 0.03)
    # The windows' rubber as one sees it from inside, over the joint of glass, seal and lining, all the way round (the old seals behind it are the body's own).
    lip(22, "Cabin_Roof", 0.0185, 0.0125, 0.0080)
    lip(23, "Cabin_Roof", 0.0100, 0.0100, 0.0060)
    for c, side in ((21, "Cabin_Door_L"), (20, "Cabin_Door_L"), (25, "Cabin_Door_R"), (24, "Cabin_Door_R")):
        lip(c, side, 0.0070, 0.0060, 0.0050)


def lip(c, node, over, out, high):
    """A rubber lip round the inner side of the old glass c: `over` the glass, `out` over its border, `high`."""
    P = spline(loop3(c)[:-1:2], 0.010, True)
    mid = P.mean(0)
    n = np.linalg.svd(P - mid, full_matrices=False)[2][2]
    n = n if n @ (np.array([0, -0.4, 0.25]) - mid) > 0 else -n             # towards the middle of the cabin
    s_ = rounded([(-over, 0.0), (out, 0.0), (out, high * 0.45), (out * 0.4, high), (-over * 0.72, high * 0.8), (-over, high * 0.4)], high * 0.2, True, 3)
    s_ = s_ if np.cross(P[1] - P[0], n) @ (mid - P[0]) < 0 else (s_ * (-1, 1))[::-1]
    car.add(node, sweep(P + n * 0.0015, s_, up=n, closed=True, mat="C_Rubber"), 0.03)


def visors():
    ceiling = lambda x, y: float(np.max(old.V[np.unique(old.T[old.comp == 0])][np.argsort(((old.V[np.unique(old.T[old.comp == 0])][:, :2] - (x, y)) ** 2).sum(1))[:3], 2]))
    for s, x in ((-1, -0.335), (1, 0.335)):
        a, b = np.array([x, 0.070, ceiling(x, 0.070) - 0.020]), np.array([x, -0.060, ceiling(x, -0.060) - 0.024])
        along_ = unit(a - b)
        out = unit(np.cross((1, 0, 0), along_))
        out = out if out[2] < 0 else -out
        V = frame(0.5 * (a + b), out, along_)
        car.add("Cabin_Roof", visor(0.360, 0.135, 0.015, 0.024, mat="C_Visor").at(V), 0.02)
        for e in (-1, 1):
            car.add("Cabin_Roof", pipe(np.array([V[:3, 3] + V[:3, 0] * e * w + V[:3, 1] * h - V[:3, 2] * d for w, h, d in ((0.150, 0.0655, 0.0), (0.196, 0.0655, 0.0), (0.200, 0.0700, 0.022))]), 0.0036, 14, mat="C_Chrome"), 0.02)


def rear_mirror():
    at = np.array([-0.012, 0.150, 0.5480])
    M = frame(at, unit(car.eye - at) + unit((0, -1, 0.03)))
    foot = np.array([0.0, 0.088, 0.6560])
    q = into(M, foot)
    body, glass = mirror(rounded([(-0.108, -0.026), (0.108, -0.026), (0.102, 0.030), (-0.102, 0.030)], [0.016, 0.016, 0.020, 0.020], True, 8), 0.026, 0.0045, 0.0018,
                         [(0.0, 0.004, -0.030), (0.0, 0.020, -0.040), (0.6 * q[0], 0.6 * q[1], 0.6 * q[2] - 0.012), tuple(q)], 0.0050, 0.0095, mat="C_Small")
    base = lathe(bent([(0.021, 0.0), (0.021, 0.004), (0.012, 0.010), (0.0, 0.011)], 0.0025, 4), 48, mat="C_Small").at(frame(foot + (0, 0, 0.004), (0, -0.25, -1), (0, 1, 0)))
    car.add("Cabin_Mirror", body.at(M) + base, 0.01)
    car.glass(shifted(M, z=0.0002), glass)


for part in (dash, dials, column, wing_mirror, doors, seats, middle, roof, visors, rear_mirror):
    part()
said(old, 60)
if "slice" in sys.argv:
    car.slice(x=-0.39, name="new_dial", low=(-0.05, -0.1), high=(0.60, 0.72))
    car.slice(x=0.0, name="new_mid", low=(-0.15, -0.1), high=(0.60, 0.75))
# The rear bench's lower edge hung out of the body's floor, which rises there, and showed in the rear wheel arches: it goes up to the floor.
for i, g in enumerate(car.nodes["Cabin_Seats"]["geo"]):
    P = g.P.copy()
    for k in np.flatnonzero((np.abs(P[:, 0]) < 0.62) & (P[:, 1] > -1.26) & (P[:, 1] < -1.10) & (P[:, 2] < -0.17)):
        floor = car.shell.ray((P[k, 0], P[k, 1], -0.90), (0, 0, 1), "body", True)
        if floor and 0 < floor[1][2] + 0.003 - P[k, 2] < 0.08:
            P[k, 2] = floor[1][2] + 0.003
    car.nodes["Cabin_Seats"]["geo"][i] = g.like(P=P)
# What came through the paint, place by place: the doors' new frames are not in the shell, so elsewhere tuck() would take the open window for the outside.
both = lambda x0, y0, z0, x1, y1, z1: [((-x1, y0, z0), (-x0, y1, z1)), ((x0, y0, z0), (x1, y1, z1))]
tuck(car, nodes="Cabin_Seats", only=both(0.46, -1.24, -0.32, 0.62, -1.08, -0.17))                       # the rear bench's ends in the wheel arches
tuck(car, nodes="Cabin_Door", leave=("C_Rubber", "C_Thread", "C_Frame"), only=both(0.66, 0.385, 0.225, 0.70, 0.520, 0.310))                                       # joint()'s sheets at the windows' front corner
car.finish(occlusion=not QUICK, windows=1.0, floor=0.12, to=car.work + "/trial" if "trial" in sys.argv else None)
