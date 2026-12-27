"""The five's cabin (Lancia Delta HF Integrale Evoluzione, 1991-94), measured off a photograph of a 1992 car: the phone's camera solved from its radio, its end vents and its wheel gave
the places on the dash used below.

blender --background --factory-startup --python cabin_five.py [-- quick]     (quick: no occlusion)"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cabin_lib import *  # noqa: E402,F403
from cabin_tuck import tuck  # noqa: E402

QUICK = "quick" in sys.argv
car = start("five")
_put = car.add


def _own_size(node, geo, size=0.015, angle=42.0):
    """car.add() cuts a whole part to the finest size any of its pieces asked for; here every piece is cut to its own (half the triangles)."""
    return _put(node, geo.split(size), 1.0, angle)


car.add = _own_size
X = -0.325                                                     # the driver's middle
car.seat(eye=(X, -0.292, 0.500))
# The old model is a rally car inside (cage, box of a dash, two shells): all of it goes, the strips in the body's gaps and the wheel arches stay.
for w, top, low in ((0.505, 0.70, -0.30), (0.525, 0.655, -0.30), (0.535, 0.595, -0.30), (0.565, 0.56, -0.30), (0.585, 0.515, -0.30), (0.605, 0.47, -0.30), (0.625, 0.42, -0.30), (0.640, 0.36, -0.30), (0.690, 0.225, -0.29),
                    (0.720, 0.20, -0.24)):
    car.drop(node="Black_Black", low=(-w, -1.19, low), high=(w, 0.57, top))
car.drop(node="Black_Black", low=(-0.70, -1.19, 0.05), high=(0.70, 0.27, 0.285))
car.drop(node="Black_Black", low=(-0.64, -1.52, 0.0), high=(0.64, -1.19, 0.40))                                     # the old bench
for y0, y1, x, z in ((-1.32, -1.19, 0.475, 0.625), (-1.40, -1.32, 0.500, 0.545), (-1.47, -1.40, 0.535, 0.455), (-1.54, -1.47, 0.565, 0.360), (-1.62, -1.54, 0.595, 0.180)):      # the cage's rear legs
    for e in (-1, 1):
        car.drop(node="Black_Black", low=(e * x - 0.045, y0, z - (0.05 if z > 0.2 else 0.16)), high=(e * x + 0.045, y1, z + (0.05 if z > 0.2 else 0.16)))

# Single triangles of the old strips that still stand before the new trims from the seat (found by rays from the driver's eyes): their middles.
LEFT_OVER = {
    "Detail_detail 1_0": [(-0.6687, 0.3233, 0.3087), (-0.6673, 0.3395, 0.2933), (-0.6538, 0.4876, 0.2658), (-0.6523, 0.2717, 0.357), (-0.6522, 0.2895, 0.3406), (-0.6491, 0.4958, 0.2651),
        (-0.6488, 0.4848, 0.2737), (-0.6464, 0.4887, 0.2735), (-0.6463, 0.4995, 0.2651), (-0.6372, 0.4572, 0.2811), (-0.637, 0.4679, 0.2786), (-0.6361, 0.4695, 0.2747),
        (-0.6347, 0.4771, 0.275), (-0.634, 0.235, 0.3895), (-0.6336, 0.4784, 0.2716), (-0.6335, 0.2163, 0.4056), (-0.6153, 0.1646, 0.4487), (-0.6153, 0.181, 0.4352),
        (-0.6088, 0.1919, 0.4343), (-0.5991, 0.2966, 0.4046), (-0.5969, 0.1311, 0.4757), (-0.5963, 0.1141, 0.4893), (-0.5904, 0.1411, 0.4757), (-0.5775, 0.0806, 0.5151),
        (-0.5772, 0.0642, 0.5275), (-0.5711, 0.0911, 0.515), (-0.559, 0.0304, 0.5518), (-0.5589, 0.0131, 0.5639), (-0.548, -0.0184, 0.5852), (-0.537, -0.0326, 0.5945),
        (0.5986, 0.2966, 0.4046), (0.6014, 0.51, 0.2689), (0.6099, 0.3332, 0.3784), (0.6192, 0.5179, 0.2668), (0.6204, 0.5188, 0.264), (0.6236, 0.383, 0.3388), (0.627, 0.3966, 0.3246),
        (0.6327, 0.4246, 0.3072), (0.6705, 0.3812, 0.2627), (0.6757, 0.4075, 0.2462)],
    "Black_Black_0": [(-0.6786, 0.2916, 0.2694), (-0.6747, 0.29, 0.3059), (-0.6697, 0.3317, 0.2639), (-0.6696, 0.2958, 0.2692), (-0.6695, 0.3195, 0.266), (-0.6694, 0.3064, 0.2683),
        (-0.6684, 0.3663, 0.2634), (-0.6659, 0.3865, 0.2549), (-0.6644, 0.3661, 0.2758), (-0.6582, 0.3262, 0.2975), (-0.6578, 0.3856, 0.2603), (-0.6573, 0.3136, 0.3017),
        (-0.6569, 0.2921, 0.3058), (-0.6568, 0.3005, 0.3048), (-0.6526, 0.385, 0.2376), (-0.6477, 0.317, 0.3232), (-0.6475, 0.3314, 0.3099), (-0.6456, 0.3749, 0.2858),
        (-0.6431, 0.3949, 0.2651), (-0.6332, 0.2731, 0.3624), (-0.5856, 0.1328, 0.4777), (-0.5666, 0.0858, 0.5152), (-0.5386, 0.0343, 0.562), (-0.5379, 0.0104, 0.5741),
        (-0.5372, 0.0228, 0.5648), (0.5368, 0.0228, 0.5648), (0.5382, 0.0343, 0.562), (0.6328, 0.2731, 0.3624), (0.6427, 0.3949, 0.2651), (0.6452, 0.3749, 0.2858), (0.647, 0.3314, 0.3099),
        (0.6473, 0.317, 0.3232), (0.6501, -0.5594, 0.3122), (0.6522, 0.385, 0.2376), (0.6541, -0.544, 0.3122), (0.6564, 0.3005, 0.3048), (0.6565, 0.2921, 0.3058), (0.6568, 0.3136, 0.3017),
        (0.6574, 0.3856, 0.2603), (0.6578, 0.3262, 0.2975), (0.664, 0.3661, 0.2758), (0.6655, 0.3865, 0.2549), (0.668, 0.3663, 0.2634), (0.669, 0.3064, 0.2683), (0.6691, 0.3195, 0.266),
        (0.6692, 0.2958, 0.2692), (0.6693, 0.3317, 0.2639), (0.6782, 0.2916, 0.2694)],
}
for name, spots in LEFT_OVER.items():
    for spot in spots:
        car.drop(node=name, low=np.array(spot) - 0.0006, high=np.array(spot) + 0.0006)

car.material("C_Skin", "plastic_coarse", 0.034, rough=1.02)
car.material("C_Plastic", "plastic_fine", 0.032, bump=0.5)
car.material("C_Frame", "plastic_fine", 0.035, rough=0.94, bump=0.5)
car.material("C_Tunnel", "plastic_fine", 0.030, rough=1.25, bump=0.6)
car.material("C_Wheel", "leather_wheel", 0.031)
car.material("C_Spoke", "metal_satin", 0.032, rough=1.15, metal=0)
car.material("C_Gloss", "gloss_black", 0.030)
car.material("C_Suede", "alcantara", (0.255, 0.222, 0.178))
car.material("C_Lining", "lining_cloth", (0.40, 0.385, 0.36))
car.material("C_Visor", "vinyl", (0.355, 0.335, 0.305), rough=0.96, specular=0.32)
car.material("C_Carpet", "carpet", 0.042)
car.material("C_Thread", "thread", 0.050)
car.material("C_Plate", "carbon", 0.9, rough=1.5)
car.material("C_Belt", "cloth_a", 0.050, fuzz=0.1)
# The dials' yellow print by night: twice a white print's glow, or its thin strokes stay a third darker than the other cars', and with less blue, or they pale.
YELLOW = (1.8, 1.75, 0.9)
car.material("C_Needle", "plain", (0.86, 0.46, 0.07), rough=0.45, lit=(0.9, 0.6, 0.15))
car.material("C_Legend", "plain", (0.62, 0.61, 0.57), rough=0.55, lit=(0.05, 0.05, 0.045))

LEAN = math.radians(10)
G = frame((0, 0.415, 0.280), (0, -math.cos(LEAN), math.sin(LEAN)))      # the dash's face: x from the car's middle, y up the face from the end vents' upper edge, z off the vents' plane to the driver
W = frame((X, 0.205, 0.214), (0, -0.927, 0.375))                         # the wheel's hub
FC = shifted(G, X, -0.0745, -0.0290, nod=8)                              # the instruments' plate
CUT = [-0.515, 0.148, -0.133, 0.022]                                     # the frame round instruments, switches and vents: left, right, bottom, top


def on(x, s, d=0.0):
    return G[:3, 3] + G[:3, 0] * x + G[:3, 1] * s + G[:3, 2] * d


def ease(x, a, b):
    t = np.clip((np.asarray(x, float) - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def bulb(path, up, r=0.0065, flange=0.010, step=0.010, mat="C_Rubber"):
    """cabin_lib.seal() with an up direction a point (there the path is cut anew, the directions are not)."""
    p, u = np.asarray(path, float), np.broadcast_to(np.asarray(up, float), np.shape(path))
    s = lengths(p)
    t = np.linspace(0, s[-1], max(2, round(s[-1] / step)) + 1)
    pick = lambda q: np.stack([np.interp(t, s, q[:, k]) for k in range(3)], 1)
    a = np.radians(np.linspace(-60, 240, 15))
    return sweep(pick(p), np.vstack([np.stack([r * np.cos(a), r * np.sin(a)], 1), [(-r * 0.62, -r - flange), (r * 0.62, -r - flange)]]), up=pick(u), mat=mat)


def on_skin(skin, outline, d=0.0):
    """An outline given on the face (x, s) as the skin's (u, v)."""
    d = np.broadcast_to(d, (len(outline),))
    return np.array([skin.find(on(x, s, k)) for (x, s), k in zip(outline, d)])


# --- the dash ---------------------------------------------------------------------------------------------------------------------------------------------------------------
stand = lambda x: 0.040 * ease(x, -0.570, -0.518) * (1 - ease(x, 0.150, 0.200))      # how far the face comes forward under the frame
rise = lambda x: 0.018 * ease(x, -0.572, -0.515) * (1 - ease(x, 0.148, 0.225))
_ys = np.arange(0.34, 0.60, 0.008)
_xs = np.linspace(-0.60, 0.60, 25)


def _foot(x, z=0.276):
    h = np.array([car.shell.glass_over(x, y) or np.nan for y in _ys])
    k = ~np.isnan(h)
    return float(np.interp(-z, -h[k], _ys[k]))


_feet = np.array([_foot(x) for x in _xs])
foot = lambda x: float(np.interp(x, _xs, _feet) - 1.6 * max(abs(x) - 0.60, 0))         # where the windscreen comes down to the dash


def dash_skin():
    xs = np.unique(np.round(np.r_[np.linspace(-0.646, -0.575, 7), np.linspace(-0.57, -0.505, 12), np.linspace(-0.49, 0.14, 14), np.linspace(0.148, 0.23, 14), np.linspace(0.25, 0.646, 12)], 4))
    cage, radii = [], []
    for x in xs:
        d, r = float(stand(x)), float(rise(x))
        a, y1 = on(x, r, d), foot(x) + 0.004
        cage.append([on(x, -0.150, d - 0.035), on(x, -0.150, d), a, (x, a[1] * 0.42 + y1 * 0.58, a[2] - 0.0055), (x, y1, 0.2625)])
        k = float(ease(abs(x + 0.18), 0.30, 0.40))
        radii.append([0, 0.012, 0.016 - 0.009 * k, 0.07, 0])
    return loft(cage, np.array(radii), 0.007, ABOVE, smooth=False)


def dash():
    skin = dash_skin().lifted(wave(0.0005, 0.16, 1), wave(0.00022, 0.045, 7))
    L, R, B, T = CUT
    ends = [rect(s * 0.600 - 0.0415, -0.134, s * 0.600 + 0.0415, -0.0075, 0.004) for s in (-1, 1)]
    lid = rect(0.2015, -0.131, 0.5520, -0.0085, 0.006)
    middle = rect(L + 0.006, B + 0.006, R - 0.006, T - 0.0065, 0.026, 8)
    back = lambda x, off: skin.find((x, foot(x) - off, 0.272))
    u0, u1 = skin.find(on(-0.6455, -0.05))[0], skin.find(on(0.6455, -0.05))[0]
    slots, made = [], []
    for a, b in ((-0.50, -0.21), (-0.14, 0.14), (0.21, 0.50)):                      # the screen's air: three slots along the glass
        n = np.linspace(a, b, 9)
        low, up = np.array([back(x, 0.046) for x in n]), np.array([back(x, 0.031) for x in n])
        o = np.vstack([low, up[::-1]])
        slots.append(Hole(rounded(o if area2(o) > 0 else o[::-1], 0.003), 0.016, 0.0010, "C_Dark"))
        for x in np.linspace(a, b, 15)[1:-1]:
            f = skin.frame(*back(x, 0.0385))
            made.append(block(0.0022, 0.0175, 0.010, 0.0006, 0.0005).at(shifted(f, z=-0.0112)))
    holes = [Hole(on_skin(skin, o), 0.013, 0.0016) for o in ends] + [Hole(on_skin(skin, dense(lid, 0.02, True)), 0.013, 0.0016), Hole(on_skin(skin, dense(middle, 0.02, True), 0.040), 0.010, 0.0012)] + slots
    o = rect(min(u0, u1), 0.004, max(u0, u1), skin.V - 0.002, 0.003)
    car.add("Cabin_Dash", panel(skin, o, holes, 0.0016, 0.010, 0.013, mat="C_Skin") + Geo.join(made), 0.030)
    # A dark band on the inside of the windscreen's foot, as on real glass: the old model's strip has gaps in the corners, and the white bonnet showed through as chips.
    n = np.linspace(-0.660, 0.660, 67)
    glass = lambda x, z: _foot(x, z) if any(car.shell.glass_over(x, y) for y in _ys) else foot(x)
    edge = lambda z: np.array([(x, glass(x, z) - 0.0035, z) for x in n])
    car.add("Cabin_Dash", strip([edge(0.2850), edge(0.2680), edge(0.2500)], mat="C_Rubber"), 0.030)
    # The glovebox: its lid, a lock, the finger slot.
    o = on_skin(skin, dense(offset(lid, -0.0011), 0.02, True))
    door = skin.lifted(pad(o if area2(o) > 0 else o[::-1], 0.0012, 0.02))
    c, h = skin.find(on(0.388, -0.092)), skin.find(on(0.379, -0.1195))
    key = lock(0.0092, ring="C_Frame", mat="C_Plastic")
    grip = Hole(moved2(box2(0.070, 0.0085, 0.003), *h), 0.010, 0.0012, "C_Dark")
    holes, things = fit(door, [(key, c[0], c[1])])
    bar_ = sweep(np.stack([np.linspace(-0.0335, 0.0335, 5), np.full(5, -0.0030), np.full(5, 0.0012)], 1), box2(0.0024, 0.0030, 0.0008, 3), up=(0, 0, 1), mat="C_Frame").at(door.frame(*h))
    car.add("Cabin_Dash", panel(door, o, holes + [grip], 0.0026, 0.012, 0.014, mat="C_Skin").shift_uv(0.11, 0.07) + things + bar_, 0.032)
    # The end vents: a housing with two slots for the side window, a slider, eight thick vanes.
    for i, s in enumerate((-1, 1)):
        o = on_skin(skin, offset(ends[i], -0.0009))
        place = lambda x, y: skin.find(on(s * 0.600 + x, y))
        big = vent(0.0690, 0.0800, 8, tilt=-4, uprights=3, swing=6 * s, frame_w=0.0016, proud=0.0010, corner=0.0035, chord=0.014, thick=0.0030, seed=3 + i)
        top = vent(0.0710, 0.0190, 2, tilt=4, uprights=3, frame_w=0.0014, proud=0.0008, corner=0.0030, chord=0.011, thick=0.0026, tab=False, seed=5 + i)
        slide = Hole(moved2(box2(0.0690, 0.0070, 0.0028), *place(0, -0.0345)), 0.005, 0.0006, "C_Dark")
        f = skin.frame(*place(0, -0.0345))
        bits = block(0.0250, 0.0056, 0.0042, 0.0012, 0.0007).at(shifted(f, -0.004, 0, -0.0045)) + Geo.join([sheet2(rect(-0.0092, y - 0.0003, 0.0092, y + 0.0003), mat="C_Dark", z=0.00005) for y in (-0.0012, 0.0, 0.0012)]).at(shifted(f, -0.004, 0, -0.0003))
        bits = bits + ribbon(circle(0.0017, 24), 0.0004, True).at(shifted(f, -0.0305 * s, 0, -0.0047)) + sheet2(circle(0.0014, 16), mat="C_Legend", z=0.0001).tint(0.25, 1.0, 0.45).at(shifted(f, 0.0305 * s, 0, -0.0047))
        holes, things = fit(skin, [(big, *place(0, -0.0800)), (top, *place(0, -0.0195))])
        car.add("Cabin_Dash", panel(skin, o, holes + [slide], 0.0016, 0.012, 0.010, mat="C_Frame") + things + bits, 0.030)
    return skin


def frame_and_middle():
    """The big rounded frame: left the instruments' tunnel, right a plate with switches, two small dials, vents."""
    L, R, B, T = CUT
    at = lambda d: Plane(shifted(G, z=d), [wave(0.0002, 0.1, 4)])
    outer, inner = rect(L, B, R, T, 0.031, 9), rect(L + 0.0125, B + 0.0105, R - 0.0095, T - 0.0075, 0.0225, 9)
    ring = panel(at(0.0500), outer, [Hole(inner, 0.013, 0.0046, arc=6)], 0.0056, 0.017, 0.010, arc=6, mat="C_Frame")
    l, r, b, t = L + 0.0125, R - 0.0095, B + 0.0105, T - 0.0075
    split = -0.1105
    # The tunnel.
    o = rounded([(l, b), (split - 0.002, b), (split - 0.002, t), (l, t)], [0.0225, 0.007, 0.007, 0.0225], True, 9)
    mouth = panel(at(0.0405), offset(o, 0.0024), [Hole(o, 0.0890, 0.0016, wall="C_Tunnel")], 0.0004, 0.004, 0.010, mat="C_Frame")
    back = sheet2(offset(o, 0.003), mat="C_Tunnel", z=-0.0482).at(G)                    # well behind the leaning plate and its sunk faces: closer, it cut the upper dials off along a line
    # The step the cover stands on, its bright edge, ribs towards the driver.
    run = lambda y, d, a=l + 0.012, e=split - 0.012: np.array([on(x, y, d) for x in np.linspace(a, e, 12)])
    sill = sweep(run(b + 0.0022, -0.0148), box2(0.0026, 0.0026, 0.0007, 3), up=G[:3, 1], mat="C_Gloss").tint(2.2)
    ribs = Geo.join([sweep(run(b + h, d), box2(0.0075, 2 * h, 0.0008, 3), up=G[:3, 1], mat="C_Tunnel") for h, d in ((0.0030, -0.0050), (0.0021, 0.0050), (0.0012, 0.0150))])
    car.add("Cabin_Dash", ring + mouth + back + sill + ribs, 0.040)
    # The plate on the right.
    P = at(0.0405)
    o = rounded([(split, b - 0.002), (r + 0.002, b - 0.002), (r + 0.002, t + 0.002), (split, t + 0.002)], [0.002, 0.0245, 0.0245, 0.002], True, 8)
    upper, lower = rect(-0.1045, -0.0590, -0.0025, 0.0035, 0.003), rect(-0.1045, -0.1155, -0.0025, -0.0640, 0.003)
    air = [vent(0.1060, 0.0500, 4, tilt=-8, uprights=6, swing=5, frame_w=0.0018, proud=0.0016, corner=0.006, chord=0.013, thick=0.0021, seed=k) for k in (11, 12)]
    wheel_ = lambda: Fitting(lathe(bent([(0.0085, -0.0030), (0.0085, 0.0030), (0.0, 0.0030)], 0.0006, 3), 44, mat="C_Plastic", wobble=lambda a, rr, z: rr - 0.0004 * (0.5 + 0.5 * np.cos(26 * a)) * (rr > 0.004)).turn(90, (0, 1, 0)).move(0, 0, -0.0042), Hole(box2(0.0074, 0.0170, 0.0008), 0.006, 0.0005, "C_Dark"))
    placed = [(air[0], 0.0755, -0.0290), (air[1], 0.0745, -0.0860), (wheel_(), 0.0135, -0.0345), (wheel_(), 0.0125, -0.0905)]
    holes, things = fit(P, placed)
    dots = Geo.join([sheet2(circle(0.0012, 16), mat="C_Legend", z=0.0001).tint(0.25, 1.0, 0.45).at(P.frame(x, y)) for x, y in ((0.0135, -0.0075), (0.0125, -0.0635))]
                    + [ribbon(circle(0.0014, 20), 0.00035, True).at(P.frame(x, y)) for x, y in ((0.0135, -0.0530), (0.0125, -0.1090))])
    rims = Geo.join([panel(P.lifted(Lift(lambda uv: 0.0013 + 0 * uv[:, 0])), offset(o_, 0.0028), [Hole(o_, 0.0028, 0.0007)], 0.0008, 0.002, 0.010, mat="C_Frame") for o_ in (upper, lower)])
    plate_ = panel(P, o, holes + [Hole(upper, 0.0050, 0.0006, "C_Gloss"), Hole(lower, 0.0120, 0.0006)], 0.0008, 0.006, 0.010, mat="C_Frame")
    # Four keys under smoked caps.
    keys, sign = [], ("fog", "rear", "lamp", "fan")
    for i in range(4):
        y = -0.0035 - 0.0136 * i
        k = block(0.0440, 0.0106, 0.0062, 0.0010, 0.0006, dish=0.0003, mat="C_Gloss").tint(1.22, 1.18, 1.42) + icon(sign[i], 0.0052).move(-0.0145, 0, 0.0061)
        keys.append(k.at(jitter(shifted(P.frame(-0.0275, y), z=-0.0048), 40 + i, 0.15, 0.4)))
        keys.append(sweep(np.array([P.at([[x, y - 0.0068]], -0.0022)[0] for x in (-0.0520, -0.0275, -0.0035)]), box2(0.0022, 0.0022, 0.0006, 3), up=G[:3, 1], mat="C_Frame"))
    post = sweep(np.array([P.at([[-0.0530, y]], -0.0020)[0] for y in (-0.0585, -0.028, 0.0030)]), box2(0.0024, 0.0030, 0.0006, 3), up=G[:3, 0], mat="C_Frame")
    car.add("Cabin_Dash", plate_ + things + dots + rims + Geo.join(keys) + post, 0.030)
    return shifted(G, -0.0535, -0.08975, 0.0405 - 0.0118)


AMBER, PALE, RED, THIN, DISC, GREY = "#e9bd66", "#f0dcae", "#e4473c", "#767a80", "#0d0d0f", "#3b3b3f"
SPEED, REVS, SWAY = swing(0, 240, -99, 186), swing(0, 9, 90, 360), 45.0
BOOST, VOLTS, FUEL, WATER = (swing(a, b, -SWAY, SWAY) for a, b in ((0, 1.2), (9, 15), (0, 1), (50, 130)))
OIL, HEAT = swing(0, 8, -SWAY, SWAY), swing(60, 160, -SWAY, SWAY)
BIG, SMALL, APART = 0.0418, 0.0212, 0.1185
PLACES = {"speed": (-APART, 0.0010), "revs": (APART, 0.0005), "boost": (0, 0.0243), "volts": (-0.0500, -0.0212), "fuel": (0, -0.0212), "water": (0.0500, -0.0212)}


def big_dial(d, x, y, scale, low, high, every, figures, bars, red=None, by=1.0):
    """Dots at every quarter, bigger ones at the figures, bars at the four winds, a thin inner ring with a cross."""
    r = 0.0385
    d.disc(x, y, BIG + 0.0006, DISC, 0.22)
    d.arc(x, y, r * 0.565, float(scale(low)), float(scale(high)), 0.00028, THIN)
    for v in bars:
        a = math.radians(float(scale(v)))
        d.line([(x + k * r * math.sin(a), y + k * r * math.cos(a)) for k in (0.24, 0.66)], 0.00026, THIN)
    for v in np.arange(low, high + 1e-6, every / 4):
        a = math.radians(float(scale(v)))
        if min(abs(v - b) for b in bars) < 1e-6:
            d.ticks(x, y, r * 0.925, r * 1.04, [float(scale(v))], 0.00130, RED if red is not None and v >= red + 2 else AMBER)
            continue
        whole = abs(v / every - round(v / every)) < 1e-6
        d.disc(x + r * 0.975 * math.sin(a), y + r * 0.975 * math.cos(a), 0.00074 if whole else 0.00052, (RED if red is not None and v >= red - 1e-6 else AMBER) if whole else (PALE if red is None or v < red - 1e-6 else "#f08a80"))
    for v in figures:
        big = min(abs(v - b) for b in bars) < 1e-6
        wide = v * by >= 100
        d.figures(x, y, r * (0.725 if wide else 0.735), [v], scale, (0.0044 if wide else 0.0050) if big else (0.0034 if wide else 0.0038), AMBER, "digital", squeeze=0.80 if wide else 0.86, by=by)


def small_dial(d, x, y, scale, marks, words, sign, red=(), k=1.0):
    c, r = y - 0.0098 * k, 0.0200 * k
    d.disc(x, y, SMALL * k + 0.0006, DISC, 0.22)
    d.arc(x, c, r * 1.085, -SWAY * 0.86, SWAY * 0.86, 0.00024, "#9a958a")
    d.arc(x, c, r * 0.56, -SWAY * 0.92, SWAY * 0.92, 0.00024, THIN)
    d.line([(x, c + r * 0.12), (x, c + r * 0.56)], 0.00024, THIN)
    for i, a in enumerate(np.linspace(-SWAY, SWAY, 9)):
        if i % 4 == 0:
            d.ticks(x, c, r * 0.93, r * 1.045, [a], 0.00105 * k, RED if i // 4 in red else AMBER)
        else:
            t = math.radians(a)
            d.disc(x + r * 0.985 * math.sin(t), c + r * 0.985 * math.cos(t), 0.00040 * k, PALE)
    for i, m in enumerate(marks):
        a = math.radians((-1, 0, 1)[i] * SWAY)
        d.words(m, x + (0.0128 * k * (i - 1)), c + r * 0.985 * math.cos(a) - (0.0034 if i == 1 else 0.0040) * k * (1.0 if i == 1 else 1.05), 0.0031 * k, AMBER, "digital", squeeze=0.80)
    d.icon(sign, x - 0.0125 * k, y - 0.0085 * k, 0.0052 * k, AMBER, 0.00042)
    d.words(words, x + 0.0122 * k, y - 0.0088 * k, 0.0028 * k, AMBER, "bahnschrift")


def instruments():
    w, h = 0.3360, 0.0950
    d = Picture(car, "dials", w, h, 4096, GREY, 0.46, 0.006)
    x, y = PLACES["speed"]
    big_dial(d, x, y, SPEED, 0, 240, 20, range(0, 241, 20), (0, 80, 160, 240))
    d.words("km/h", x, y + 0.0125, 0.0024, "#a8a294", "bahnschrift")
    x, y = PLACES["revs"]
    big_dial(d, x, y, REVS, 0, 9, 1, range(0, 10), (0, 3, 6, 9), 6.5, 10)
    d.words("RPM x 100", x + 0.0262, y + 0.0072, 0.0021, "#c9b27c", "bahnschrift").words("VEGLIA BORLETTI", x, y + 0.0128, 0.0012, "#8b8b8b", "bahnschrift")
    fine = Picture(car, "gauges", 0.1840, 0.0460, 4096, DISC, 0.22)                    # the small ones on a sheet of their own, twice as fine as the plate's
    cell = {n: (-0.0690 + 0.0460 * i, 0.0) for i, n in enumerate(("boost", "volts", "fuel", "water"))}
    small_dial(fine, *cell["boost"], BOOST, ("0", "0.6", "1.2"), "bar", "fan")
    small_dial(fine, *cell["volts"], VOLTS, ("9", "12", "15"), "volt", "battery", (0, 2))
    small_dial(fine, *cell["fuel"], FUEL, ("0", "1/2", "1"), "fuel", "fuel", (0,))
    small_dial(fine, *cell["water"], WATER, ("50", "90", "130"), "\u00b0C", "temp", (2,))
    fine.done(lit=YELLOW)
    dim = "#7c6c46"
    for i, (x, signs) in enumerate(((-0.0640, ("lamp", "dip", "beam")), (-0.0372, (None, "fog", "fog")), (0.0372, (None, "park", "rear")), (0.0640, ("hazard", "belt", None)))):
        for j, sign in enumerate(signs):
            y = 0.0400 - 0.0163 * j
            d.disc(x, y, 0.0067, "#1d1d20", 0.30)
            if sign:
                d.icon(sign, x, y, 0.0068, dim, 0.00050)
    for x, y in ((-0.0790, -0.0385), (0.0780, -0.0385)):
        d.disc(x, y, 0.0064, "#28282b", 0.30)
    d.done(lit=YELLOW)
    rounds = {n: (BIG if n in ("speed", "revs") else SMALL) for n in PLACES}
    plate_ = d.face(rect(-w / 2, -h / 2, w / 2, h / 2, 0.004), [circle(r, 96, *PLACES[n]) for n, r in rounds.items()]).split(0.012)
    deep = 0.0032
    faces = Geo.join([d.face(circle(r + 0.0005, 96, *PLACES[n]), z=-deep) if n not in cell else fine.face(circle(r + 0.0005, 96, *cell[n]), z=-deep).move(PLACES[n][0] - cell[n][0], PLACES[n][1] - cell[n][1]) for n, r in rounds.items()])
    wells = Geo.join([tube(r, deep, ring="C_Tunnel", ring_w=0.0013 if r > 0.03 else 0.0008, proud=0.0009, sides=96, lip=0.001).move(*PLACES[n]) for n, r in rounds.items()])
    border = sweep(np.c_[rect(-w / 2, -h / 2, w / 2, h / 2, 0.004), np.zeros(28)], box2(0.0024, 0.0030, 0.0008, 3), up=(0, 0, 1), closed=True, mat="C_Tunnel")
    car.add("Cabin_Dash", (plate_ + faces + wells + border).at(FC), 0.040)
    face = lambda n, y=0.0: shifted(FC, PLACES[n][0], PLACES[n][1] - y, -deep)
    hand = needle(0.0368, 0.0085, 0.0022, 0.0016, 0.0008, 0.0060, 0.0014, 0.0017)
    small = needle(0.0202, 0.0068, 0.0013, 0.0011, 0.0006, 0.0032, 0.0011, 0.0016)
    car.needle("speed_kmh", face("speed"), hand, table(SPEED, 0, 240))
    car.needle("rpm", face("revs"), hand, table(REVS, 0, 9))
    for g, n, s, lo, hi in (("boost", "boost", BOOST, 0, 1.2), ("volts", "volts", VOLTS, 9, 15), ("fuel", "fuel", FUEL, 0, 1), ("water", "water", WATER, 50, 130)):
        car.needle(g, face(n, 0.0098), small, table(s, lo, hi))
    # The odometer's drums behind their window.
    x, y = PLACES["speed"]
    win = plate(box2(0.0262, 0.0056, 0.0006), 0.0006, 0.0002, [box2(0.0238, 0.0036, 0.0003)], mat="C_Dark").move(x, y - 0.0140, -deep + 0.0008)
    car.add("Cabin_Dash", win.at(FC))
    car.live("odo", shifted(FC, x, y - 0.0140, -deep + 0.0003), 0.0238, 0.0034, "white")


def oil_dials(place):
    """The two small dials between instruments and vents."""
    w, h, k = 0.1030, 0.0525, 1.06
    d = Picture(car, "oils", w, h, 4096, "#434449", 0.28, 0.005)
    at = {"oil_pressure": (-0.0255, 0.0), "oil_temp": (0.0255, 0.0)}
    small_dial(d, *at["oil_pressure"], OIL, ("0", "4", "8"), "bar", "oil", (0,), k)
    small_dial(d, *at["oil_temp"], HEAT, ("60", "110", "160"), "\u00b0C", "oil", (2,), k)
    d.done(lit=YELLOW)
    r, deep = SMALL * k, 0.0022
    g = d.face(None, [circle(r, 80, *p) for p in at.values()]) + Geo.join([d.face(circle(r + 0.0005, 80, *p), z=-deep) + tube(r, deep, ring="C_Tunnel", ring_w=0.0008, proud=0.0007, lip=0.001).move(*p) for p in at.values()])
    car.add("Cabin_Dash", g.at(place), 0.04)
    small = needle(0.0202 * k, 0.0068 * k, 0.0013, 0.0011, 0.0006, 0.0032, 0.0011, 0.0014)
    for n, s, lo, hi in (("oil_pressure", OIL, 0, 8), ("oil_temp", HEAT, 60, 160)):
        car.needle(n, shifted(place, at[n][0], at[n][1] - 0.0098 * k, -deep), small, table(s, lo, hi))


def shelf():
    """The long tray under the face, its padded lip."""
    xs = np.linspace(-0.646, 0.646, 28)
    cage = [[on(x, -0.140, -0.018), on(x, -0.186, -0.010), on(x, -0.196, 0.030), on(x, -0.192, 0.086), on(x, -0.174, 0.092), on(x, -0.174, 0.118), on(x, -0.222, 0.122), on(x, -0.232, 0.060)] for x in xs]
    skin = loft(cage, [0, 0.014, 0.05, 0.012, 0.011, 0.013, 0.016, 0], 0.008, ABOVE).lifted(wave(0.0007, 0.12, 5), wave(0.0002, 0.04, 6))
    car.add("Cabin_Dash", panel(skin, skin.whole(0.002, 0.003), (), 0.0015, 0.008, 0.015, mat="C_Skin"), 0.034)


# --- the steering wheel: Momo, 370 mm, three slotted spokes -------------------------------------------------------------------------------------------------------------------
def shield(r, x=0.0, y=0.0, n=16):
    """A badge's three-cornered shield standing on its point."""
    p = [(r * math.cos(math.radians(a)), r * math.sin(math.radians(a))) for a in (152, 270, 28)]
    out = []
    for i in range(3):
        a, b = np.array(p[i]), np.array(p[(i + 1) % 3])
        m = (a + b) / 2
        m = m + unit(m) * r * 0.36
        t = np.linspace(0, 1, n)[:-1, None]
        out.append((1 - t) ** 2 * a + 2 * t * (1 - t) * m + t ** 2 * b)
    return np.vstack(out) + (x, y)


def badge():
    d = Picture(car, "badge", 0.0440, 0.0440, 1024, "#0b0c0e", 0.14)
    silver, grey = "#d3d6d9", "#686c72"
    d.line(circle(0.0206, 96), 0.00050, silver, True).line(circle(0.0193, 96), 0.00028, "#8d9095", True)
    d.line(shield(0.0186), 0.00055, silver, True).line(shield(0.0174), 0.00025, "#8d9095", True)
    d.disc(0, 0, 0.0108, grey, 0.30)
    for a in (45, 135, 225, 315):
        c = [(0.0021 * s * math.cos(math.radians(a)) + 0 * s, 0) for s in (0,)]
        wedge = [(0.0088 * math.cos(math.radians(a + t)), 0.0088 * math.sin(math.radians(a + t))) for t in np.linspace(-31, 31, 9)] + [(0.0030 * math.cos(math.radians(a)), 0.0030 * math.sin(math.radians(a)))]
        d.shape(wedge if len(c) else wedge, "#0b0c0e").line(wedge, 0.00022, silver, True)
    d.line(circle(0.0108, 72), 0.00042, silver, True).line(circle(0.0118, 72), 0.00022, "#a5a8ac", True)
    d.shape(moved2(rect(-0.0074, -0.0027, 0.0074, 0.0027), 0, 0.0004, -5), "#101318").words("LANCIA", 0, 0.0004, 0.0024, silver, "timesbd", -5, 0.98)
    return d.done()


def wheel():
    R, arms, reach = 0.1850, (10.0, 170.0, 270.0), 0.1180
    leather, _ = rim(R, 0.0150, 0.0148, [Stub(a, reach, 0.0325, 0.0095, 0.020, -0.0035) for a in arms], voxel=0.00205, seam=22.0, thread=0.00062, pitch=0.0044, seed=6)
    hz = -0.0120
    slot = lambda a: np.array([(math.cos(math.radians(a)) * r - math.sin(math.radians(a)) * q, math.sin(math.radians(a)) * r + math.cos(math.radians(a)) * q)
                               for r, q in rounded([(0.0540, -0.0072), (0.0980, -0.0034), (0.0980, 0.0034), (0.0540, 0.0072)], [0.0034, 0.0022, 0.0022, 0.0034], True, 5)])
    metal = spokes([(a, reach + 0.012, 0.0480, 0.0300) for a in arms], 0.0400, 0.016, 0.0045, 0.0007, 0.0085, -0.0015, [slot(a) for a in arms])
    pad_ = lathe(bent([(0.0412, hz - 0.006), (0.0412, hz + 0.0060), (0.0385, hz + 0.0108), (0.0312, hz + 0.0088), (0.0302, hz + 0.0078), (0.0236, hz + 0.0078), (0.0232, hz + 0.004)], [0, 0.004, 0.005, 0.0012, 0.0008, 0.0008, 0], 6), 128, mat="C_Frame")
    horn = lathe(bent([(0.0229, hz + 0.002), (0.0229, hz + 0.0098), (0.0212, hz + 0.0112), (0.0206, hz + 0.0100)], [0, 0.0012, 0.0008, 0], 5), 112, mat="C_Gloss")
    d = badge()
    disc = d.face(circle(0.0208, 96)).split(0.003)
    disc = disc.map(lambda P: P + np.stack([0 * P[:, 0], 0 * P[:, 0], hz + 0.0102 + 0.0012 * (1 - (np.hypot(P[:, 0], P[:, 1]) / 0.0208) ** 2)], 1))
    collar = lathe(bent([(0.0400, -0.080), (0.0400, -0.034), (0.0360, hz - 0.008)], 0.004), 72, mat="C_Plastic")
    for a in (30, 150):
        leather = leather.worn((0.170 * math.cos(math.radians(a)), 0.170 * math.sin(math.radians(a)), 0.010), 0.05, 1.3)
    return leather + metal + pad_ + horn + disc + collar


# --- the column: a round shroud behind the hub, stalks, the lock ----------------------------------------------------------------------------------------------------------------
def column():
    bell = lathe(bent([(0.0430, -0.205), (0.0425, -0.080), (0.0425, -0.050), (0.0390, -0.0440), (0.0300, -0.0430)], [0, 0.02, 0.006, 0.004, 0], 6), 96, mat="C_Frame").move(0, -0.010, 0)
    low = plate(rounded([(-0.052, -0.088), (0.052, -0.088), (0.060, -0.020), (0.052, 0.020), (-0.052, 0.020), (-0.060, -0.020)], 0.016, True), 0.130, 0.005, mat="C_Plastic").move(0, 0, -0.072)
    ridged = lambda a, r, z: r
    def grip(path, legend=None):
        g = stalk(path, 0.0045, 0.052, 0.0095, 0.80, square=0.30, mat="C_Plastic", grip="C_Plastic", legend=legend)
        p = spline(np.asarray(path, float), 0.004)
        way, end = unit(p[-1] - p[-6]), p[-1]
        rings = [sweep(np.array([end - way * (0.004 + 0.0032 * k + e) for e in (0.0011, 0.0, -0.0011)]), circle(1.0, 24) * (0.0100, 0.0081), up=(0, 0, 1), mat="C_Plastic") for k in range(8)]
        return g + Geo.join(rings)
    left = grip([(-0.050, 0.006, -0.066), (-0.080, 0.010, -0.060), (-0.150, 0.021, -0.052), (-0.212, 0.030, -0.048)], icon("beam", 0.0075).move(-0.006, 0, 0))
    under = grip([(-0.050, -0.026, -0.076), (-0.080, -0.032, -0.072), (-0.140, -0.044, -0.066), (-0.192, -0.055, -0.062)], icon("left", 0.0060).move(-0.006, 0, 0))
    right = grip([(0.050, 0.006, -0.066), (0.080, 0.012, -0.060), (0.145, 0.027, -0.052), (0.200, 0.040, -0.048)], icon("wiper", 0.0075).move(0.006, 0, 0))
    boss = lathe(bent([(0.0215, -0.060), (0.0215, -0.003), (0.0170, 0.0)], 0.003), 48, mat="C_Plastic") + lathe([(0.0170, 0.0), (0.0150, 0.0004)], 48, mat="C_Plastic")
    key = (boss + lock(0.0150, key=True).geo).at(shifted(np.eye(4), 0.068, -0.060, -0.080, yaw=20, nod=4))
    car.add("Cabin_Dash", (bell + low + left + under + right + key).at(W), 0.050)


# --- the mirror ---------------------------------------------------------------------------------------------------------------------------------------------------------------
def rear_mirror():
    at = np.array([-0.012, 0.135, 0.5270])
    M = frame(at, unit(car.eye - at) + unit((0, -1, 0.02)))
    base = np.array([0.0, 0.185, 0])
    base[2] = car.shell.glass_over(base[0], base[1]) - 0.0005
    slope = np.array(car.shell.ray((base[0], base[1] + 0.03, 0.0), (0, 0, 1), "glass", True)[1]) - base
    down = unit(np.cross(unit(slope), (1, 0, 0)))
    down = down if down[2] < 0 else -down
    q = into(M, base + down * 0.016)
    body, glass = mirror(box2(0.236, 0.0700, 0.0140, 8), 0.030, 0.0050, 0.0018, [(0.0, 0.010, -0.024), tuple(0.5 * np.array([0.0, 0.010, -0.034]) + 0.5 * q), tuple(q)], 0.0058, 0.0100, mat="C_Plastic")
    wedge = taper(box2(0.034, 0.030, 0.005, 5), box2(0.018, 0.016, 0.005, 5), 0.018, 0.0025, mat="C_Plastic").at(frame(base, down, -unit(slope)))
    lever = plate(rounded([(-0.0075, -0.012), (0.0075, -0.012), (0.0060, 0.012), (-0.0060, 0.012)], 0.004), 0.0055, 0.0016, mat="C_Plastic").at(shifted(M, 0.0, -0.0400, -0.010, nod=8))
    car.add("Cabin_Mirror", body.at(M) + wedge + lever, 0.01)
    car.glass(shifted(M, z=0.0002), glass)


# --- pillars, door tops: what frames the view --------------------------------------------------------------------------------------------------------------------------------
# The windscreen's and the door's edge of the left pillar as the driver sees them, from the dash up.
SCREEN = np.array([(-0.664, 0.500, 0.245), (-0.650, 0.445, 0.290), (-0.622, 0.362, 0.360), (-0.601, 0.262, 0.435), (-0.584, 0.205, 0.480), (-0.565, 0.159, 0.518), (-0.548, 0.119, 0.549), (-0.533, 0.083, 0.576), (-0.516, 0.053, 0.598), (-0.500, 0.026, 0.616), (-0.480, 0.004, 0.632)])
DOOR = np.array([(-0.690, 0.400, 0.232), (-0.675, 0.345, 0.283), (-0.645, 0.262, 0.363), (-0.609, 0.172, 0.443), (-0.589, 0.122, 0.483), (-0.573, 0.082, 0.516), (-0.560, 0.043, 0.543), (-0.549, 0.010, 0.567), (-0.538, -0.020, 0.587), (-0.529, -0.048, 0.604), (-0.525, -0.085, 0.614)])


def pillar(s):
    a, b = SCREEN * (-s, 1, 1), DOOR * (-s, 1, 1)
    way = unit(np.gradient(a, axis=0))
    n = np.cross(way, unit(b - a))
    n = n * np.sign((n * (np.array([0, -0.3, 0.4]) - a)).sum(1))[:, None]
    n = unit(n)
    e = b - a
    cage = np.stack([a + n * 0.001 - e * 0.02, a + n * 0.0150 + e * 0.06, a + n * 0.0185 + e * 0.60, a + n * 0.004 + e * 0.80], 1)
    skin = loft(cage, [0, 0.009, 0.012, 0], 0.008, (0, -0.4, 0.35)).lifted(wave(0.0004, 0.10, 9))
    m = [Hole(circle(0.0085, 32, *skin.find(cage[3].mean(0))), 0.0012, 0.0005, "C_Skin")]
    trim = panel(skin, skin.whole(0.001, 0.002), m, 0.0008, 0.004, 0.010, mat="C_Skin")
    rubber = bulb(b + n * 0.004 - e * 0.13, n, 0.0068, 0.012)
    car.add("Cabin_Roof", trim + rubber, 0.030)


def door_top(s):
    """The padded rail under the window, the glass's rubber lip, the corner that carries the outside mirror and its knob."""
    ys = np.linspace(0.452, -0.560, 24)
    z = lambda y: 0.262 - 0.0315 * (y + 0.52) / 0.95
    cage = [[(s * 0.690, y, z(y) - 0.004), (s * 0.686, y, z(y) + 0.006), (s * (0.6545 + 0.004 * float(ease(y, 0.25, 0.42))), y, z(y) + 0.0015), (s * (0.6500 + 0.004 * float(ease(y, 0.25, 0.42))), y, z(y) - 0.082), (s * 0.668, y, z(y) - 0.090)] for y in ys]
    skin = loft(cage, [0, 0.004, 0.017, 0.006, 0], 0.010, ABOVE).lifted(wave(0.0006, 0.15, 12), wave(0.0002, 0.05, 13))
    rail = panel(skin, skin.whole(0.001, 0.002), (), 0.0008, 0.004, 0.014, mat="C_Skin")
    lip = sweep(np.array([(s * 0.6905, y, z(y) + 0.0065) for y in np.linspace(0.36, -0.545, 24)]), box2(0.0050, 0.0110, 0.0022, 4), up=(0, 0, 1), mat="C_Rubber")
    car.add("Cabin_Door_L" if s < 0 else "Cabin_Door_R", rail + lip, 0.036)
    # The corner piece.
    c = np.array([(s * 0.6830, 0.262, z(0.262) + 0.004), (s * 0.6790, 0.405, z(0.405) + 0.002), (s * 0.6480, 0.268, z(0.268) + 0.112)])
    f = frame(c.mean(0), np.cross(c[1] - c[0], c[2] - c[0]) * (1 if np.cross(c[1] - c[0], c[2] - c[0])[0] * s < 0 else -1), (0, 0, 1))
    o = into(f, c)[:, :2]
    o = rounded(o if area2(o) > 0 else o[::-1], 0.010)
    sail = panel(Plane(f, [wave(0.0003, 0.08, 14)]), o, (), 0.0030, 0.012, 0.010, mat="C_Plastic")
    m = into(f, [np.array([s * 0.675, 0.305, z(0.305) + 0.034])])[0]
    cone = lathe(bent([(0.0165, 0.0), (0.0150, 0.004), (0.0085, 0.014), (0.0050, 0.017), (0.0050, 0.026)], [0, 0.002, 0.004, 0.002, 0], 5), 48, mat="C_Rubber")
    lever = lathe(bent([(0.0050, 0.025), (0.0078, 0.028), (0.0074, 0.050), (0.0, 0.052)], [0, 0.002, 0.003, 0], 5), 40, mat="C_Plastic", wobble=lambda a, r, zz: r - 0.0007 * (0.5 + 0.5 * np.cos(10 * a)) * ((zz > 0.029) & (zz < 0.047)))
    car.add("Cabin_Door_L" if s < 0 else "Cabin_Door_R", sail.at(np.eye(4)) + (cone + lever).at(shifted(f, m[0], m[1], 0.0, nod=16, yaw=-14 * s)), 0.024)


# --- the centre stack and the console ----------------------------------------------------------------------------------------------------------------------------------------
def radio():
    """A cassette radio of the time: its face drawn, its keys and knobs stand out."""
    w, h = 0.1800, 0.0520
    d = Picture(car, "radio", w, h, 2048, "#17171a", 0.36, 0.01)
    ink, dimmed = "#c9c7bf", "#85847e"
    d.shape(rect(-0.0885, -0.0245, 0.0885, 0.0245, 0.002), "#1c1c20").shape(rect(-0.028, 0.0060, 0.052, 0.0190, 0.0012), "#070708", 0.18)
    d.shape(rect(-0.0860, 0.0045, -0.0300, 0.0205, 0.0010), "#0a1420", 0.15).words("98.7", -0.0520, 0.0125, 0.0075, "#7fd0ff", "digital", squeeze=0.95).words("FM", -0.0780, 0.0155, 0.0028, "#5fb0e0").words("ST", -0.0780, 0.0095, 0.0024, "#3f7ca0")
    d.words("CASSETTE", 0.004, 0.0125, 0.0026, dimmed, "arialbd", spacing=0.0008).words("AUTO REVERSE", 0.034, 0.0125, 0.0016, dimmed, "arial")
    for i in range(6):
        d.words(str(i + 1), -0.0190 + 0.0150 * i, -0.0108, 0.0021, ink)
    d.words("CLARION", 0.0715, 0.0215, 0.0016, dimmed).words("VOL", -0.0730, -0.0035, 0.0016, dimmed).words("TUNE", 0.0720, -0.0060, 0.0016, dimmed)
    d.done(lit=0.35)
    g = d.face(None, step=0.02)
    for i in range(6):
        g = g + block(0.0140, 0.0066, 0.0024, 0.0009, 0.0006, mat="C_Plastic").tint(2.6).move(-0.0190 + 0.0150 * i, -0.0185, 0)
    g = g + block(0.0330, 0.0070, 0.0022, 0.0009, 0.0006, mat="C_Plastic").tint(2.2).move(-0.0080, -0.0030, 0) + block(0.0330, 0.0070, 0.0022, 0.0009, 0.0006, mat="C_Plastic").tint(2.2).move(0.0270, -0.0030, 0)
    g = g + knob(0.0092, 0.0095, 30, 0.0004, mat="C_Plastic").geo.tint(1.5).move(-0.0730, -0.0145, 0) + knob(0.0072, 0.0075, 26, 0.0004, mat="C_Plastic").geo.tint(1.5).move(0.0735, -0.0155, 0)
    return g + knob(0.0040, 0.0030, 0, mark=None, mat="C_Plastic").geo.tint(1.8).move(0.0720, 0.0110, 0) + block(0.0085, 0.0105, 0.0026, 0.0012, 0.0006, mat="C_Plastic").tint(1.8).move(0.0590, 0.0120, 0)


def stack():
    c, d = 0.0055, 0.0750
    P = Plane(shifted(G, z=d), [wave(0.0002, 0.09, 21)])
    outer = rounded([(c - 0.0975, -0.3540), (c + 0.0975, -0.3540), (c + 0.1100, -0.1385), (c - 0.1100, -0.1385)], [0.003, 0.003, 0.017, 0.017], True, 8)
    inner = rounded([(c - 0.0895, -0.3480), (c + 0.0895, -0.3480), (c + 0.1015, -0.1475), (c - 0.1015, -0.1475)], [0.002, 0.002, 0.010, 0.010], True, 6)
    ring = panel(P, outer, [Hole(inner, 0.007, 0.0028, arc=4)], 0.0042, 0.230, 0.012, arc=4, mat="C_Frame")
    Q = Plane(shifted(G, z=d - 0.0065), [wave(0.0002, 0.09, 22)])
    placed, legend = [], ("rear", "fog", "hazard", "wiper", "washer")
    for i, sign in enumerate(legend):
        placed.append((button(0.0268, 0.0225, 0.0022, 0.0016, 0.0008, 0.0005, mat="C_Plastic", legend=icon(sign, 0.0078).tint(1, 0.25, 0.12) if sign == "hazard" else icon(sign, 0.0078)), c - 0.0775 + 0.0285 * i, -0.2395))
    dimmer = Fitting(lathe(bent([(0.0095, -0.0150), (0.0095, 0.0150), (0.0, 0.0150)], 0.0008, 3), 48, mat="C_Plastic", wobble=lambda a, r, z: r - 0.0005 * (0.5 + 0.5 * np.cos(30 * a)) * (r > 0.005)).turn(90, (0, 1, 0)).move(0, -0.0045, -0.0062)
                     + sheet2(np.array([(-0.009, 0.0065), (0.009, 0.0045), (0.009, 0.0092)]), mat="C_Legend", z=0.0001), Hole(moved2(box2(0.0325, 0.0080, 0.0010), 0, -0.0045), 0.008, 0.0005, "C_Dark"))
    placed.append((dimmer, c + 0.0680, -0.2395))
    for i, r in enumerate((0.0200, 0.0200, 0.0200)):
        placed.append((knob(r, 0.0135, 0, edge=0.0024, taper=0.95, mark="line", mat="C_Plastic", turn=(-60, 25, 80)[i]), c - 0.0660 + 0.0660 * i, -0.3180))
    holes, things = fit(Q, placed)
    slide = rect(c - 0.0880, -0.2880, c + 0.0880, -0.2610, 0.002)
    mouth = rect(c - 0.0925, -0.2170, c + 0.0925, -0.1590, 0.0022)
    face = panel(Q, offset(inner, 0.0015), holes + [Hole(slide, 0.0030, 0.0006, "C_Gloss"), Hole(mouth, 0.0040, 0.0007, "C_Dark")], 0.0008, 0.006, 0.012, mat="C_Plastic")
    bars = Geo.join([sweep(np.array([Q.at([[x, y]], 0.0006)[0] for x in np.linspace(c - 0.0895, c + 0.0895, 9)]), box2(0.0036, 0.0044, 0.0014, 4), up=G[:3, 1], mat="C_Frame") for y in (-0.2230, -0.2565, -0.2920)])
    S = shifted(G, z=d - 0.0065 - 0.0028)
    cool = Geo.join([sheet2(rect(x0, -0.2790, x1, -0.2745), mat="C_Legend", z=0.0001).tint(*k) for x0, x1, k in ((c - 0.0220, c - 0.0010, (0.10, 0.22, 0.85)), (c - 0.0010, c + 0.0200, (0.95, 0.12, 0.08)))]).at(S)
    prints = Geo.join([icon(n, 0.0070).at(shifted(S, c + x, -0.2700)) for n, x in (("screen", 0.0450), ("fan", 0.0600), ("recirc", 0.0750), ("up", -0.0700), ("down", -0.0560))])
    tabs = Geo.join([block(0.0060, 0.0110, 0.0070, 0.0014, 0.0008, mat="C_Plastic").tint(1.6).at(shifted(S, c + x, -0.2800)) for x in (-0.0700, 0.0080, 0.0600)])
    lamps = Geo.join([icon(n, 0.0062).tint(0.8).at(shifted(Q.frame(c + x, -0.3370), z=0.0002)) for n, x in (("fan", -0.0330), ("snow", 0.0330))])
    unit_ = radio().at(shifted(G, c, -0.1880, d - 0.0065 - 0.0012))
    sleeve = panel(Plane(shifted(G, c, -0.1880, d - 0.0065 + 0.0010)), box2(0.1885, 0.0590, 0.0028), [Hole(box2(0.1800, 0.0520, 0.0014), 0.0024, 0.0006)], 0.0009, 0.004, mat="C_Plastic")
    car.add("Cabin_Console", ring + face + things + bars + cool + prints + tabs + lamps + unit_ + sleeve, 0.036)


def console():
    """From the stack's foot back between the seats: an ashtray's lid, the patterned plate with the lever, the handbrake."""
    line = [(0.330, -0.046), (0.285, -0.062), (0.235, -0.086), (0.150, -0.100), (0.030, -0.108), (-0.090, -0.112), (-0.250, -0.116), (-0.480, -0.120)]
    half = lambda y: 0.082 - 0.010 * float(ease(-y, -0.25, 0.10))
    cage = [[(-half(y) - 0.012, y, z - 0.115), (-half(y), y, z), (half(y), y, z), (half(y) + 0.012, y, z - 0.115)] for y, z in line]
    skin = loft(cage, [0, 0.011, 0.011, 0], 0.010, ABOVE).lifted(wave(0.0005, 0.12, 25))
    place = lambda x, y: skin.find((x, y, float(np.interp(-y, [-a for a, _ in line], [b for _, b in line]))))
    def patch(x0, y0, x1, y1, r):
        o = np.array([place(*q) for q in dense(rect(x0, y0, x1, y1, r), 0.02, True)])
        return o if area2(o) > 0 else o[::-1]
    lid, plate_, pit = patch(-0.066, 0.218, 0.066, 0.272, 0.006), patch(-0.062, 0.000, 0.062, 0.206, 0.004), patch(-0.033, -0.330, 0.033, -0.070, 0.016)
    car.add("Cabin_Console", panel(skin, skin.whole(0.001, 0.002), [Hole(lid, 0.012, 0.0014), Hole(plate_, 0.004, 0.0012), Hole(pit, 0.030, 0.0030, "C_Dark")], 0.0008, 0.004, 0.020, mat="C_Skin"), 0.046)
    top = skin.lifted(Lift(lambda uv: 0.0010 + 0 * uv[:, 0]))
    car.add("Cabin_Console", panel(top, offset(lid, -0.0012), (), 0.0022, 0.010, 0.012, mat="C_Plastic"), 0.018)
    car.add("Cabin_Console", panel(skin.lifted(Lift(lambda uv: -0.0012 + 0 * uv[:, 0])), offset(plate_, -0.0008), (), 0.0006, 0.002, 0.014, mat="C_Plate"), 0.018)
    for x, y in ((-0.056, 0.199), (0.056, 0.199), (-0.056, 0.007), (0.056, 0.007)):
        car.add("Cabin_Console", screw(0.0032, 0.0014, "hex", mat="C_Plastic").geo.at(shifted(top.frame(*place(x, y)), z=-0.0020)))
    b = top.frame(*place(0.0, 0.118))
    b = frame(b[:3, 3], b[:3, 2], (0, 1, 0))
    gaiter = boot(box2(0.0760, 0.1240, 0.026, 8), 0.0135, 0.062, 4, 0.0050, (0.002, -0.012), 64, 4, "C_Rubber")
    foot_ = plate(offset(box2(0.0760, 0.1240, 0.026, 8), 0.004), 0.004, 0.0014, mat="C_Rubber").move(0, 0, 0.0035)
    a, k = np.array([0.002, -0.014, 0.050]), np.array([0.012, -0.050, 0.190])
    stick = pipe(np.array([a, a + (k - a) * 0.5, k]), 0.0062, 20, mat="C_Gloss", up=(0, 1, 0))
    ball_ = lathe(np.vstack([[(0.0085, -0.0225)], [(0.0212 * math.cos(t), 0.0212 * math.sin(t)) for t in np.linspace(-1.16, math.pi / 2, 18)]]), 56, mat="C_Gloss").at(frame(k, k - a, (0, 1, 0)))
    car.add("Cabin_Console", (gaiter + foot_ + stick + ball_).at(b), 0.030)
    # The handbrake.
    base, tip = np.array([0.004, -0.315, -0.128]), np.array([0.004, -0.085, -0.052])
    w = unit(tip - base)
    arm = sweep(np.array([base, base + w * 0.10, base + w * 0.13]), box2(0.020, 0.024, 0.005), up=(0, 0, 1), mat="C_Plastic")
    hold = sweep(np.array([base + w * t for t in np.linspace(0.105, 0.232, 12)]), box2(0.0290, 0.0330, 0.0115, 6), up=(0, 0, 1), ends="round", round_end=0.004, mat="C_Wheel")
    push = lathe(bent([(0.0075, 0.0), (0.0075, 0.010), (0.0, 0.011)], 0.0025), 28, mat="C_Plastic").at(frame(base + w * 0.231, w, (0, 0, 1)))
    car.add("Cabin_Console", arm + hold + push, 0.030)


# --- the doors under their rail -----------------------------------------------------------------------------------------------------------------------------------------------
def door_card(s):
    node = "Cabin_Door_L" if s < 0 else "Cabin_Door_R"
    ys = np.linspace(0.452, -0.560, 22)
    z = lambda y: 0.262 - 0.0315 * (y + 0.52) / 0.95 - 0.080
    cage = [[(s * 0.675, y, z(y) + 0.006), (s * 0.6595, y, z(y) - 0.004), (s * 0.6590, y, 0.010), (s * 0.6560, y, -0.060), (s * 0.6620, y, -0.265), (s * 0.690, y, -0.285)] for y in ys]
    skin = loft(cage, [0, 0.006, 0.05, 0.05, 0.012, 0], 0.012, ABOVE)
    y0, y1 = 0.447, -0.555
    at = lambda y, h: skin.find((s * 0.659, y, h))
    split = lambda y: -0.012 - 0.050 * float(ease(-y, 0.05, 0.45)) + 0.040 * float(ease(y, 0.10, 0.42))
    n = np.linspace(y0, y1, 24)
    up = np.array([at(y, z(y) - 0.0035) for y in n])
    mid = np.array([at(y, split(y)) for y in n])
    low = np.array([at(y, -0.262) for y in n])
    def shape(a, b, gap):
        o = np.vstack([a + (0, -gap if a[0, 1] > b[0, 1] else gap), b[::-1] + (0, gap if a[0, 1] > b[0, 1] else -gap)])
        return rounded(o if area2(o) > 0 else o[::-1], 0.004)
    o = shape(up, mid, 0.0004)
    cloth = skin.lifted(pad(o, 0.0050, 0.030), wave(0.0007, 0.13, 31), creases([[at(0.31, 0.10), at(0.27, 0.06), at(0.24, 0.045)], [at(-0.40, 0.09), at(-0.42, 0.05)]], 0.0009, 0.006))
    car.add(node, panel(cloth, o, (), 0.0018, 0.008, 0.018, mat="C_Suede").shift_uv(0.07 * s, 0.05), 0.042)
    o = shape(mid, low, 0.0004)
    mouth = skin.find((s * 0.659, 0.270, -0.155))
    cone = grille(circle(0.062, 48, *mouth), 0.0018, 0.0078)
    car.add(node, panel(skin.lifted(wave(0.0005, 0.15, 33)), o, cone, 0.0014, 0.008, 0.018, mat="C_Skin"), 0.042)
    ring = lathe(bent([(0.0720, -0.001), (0.0700, 0.0045), (0.0650, 0.0045), (0.0640, 0.0004)], 0.0016, 4), 80, mat="C_Plastic").at(skin.frame(*mouth))
    pipe_ = pipe(skin.at(mid[1:-1], 0.0022), 0.0022, 10, mat="C_Skin", up=(1, 0, 0))
    car.add(node, ring + pipe_, 0.040)
    # The loop one pulls it shut by; it widens into the armrest.
    path = spline([(s * 0.664, 0.290, 0.052), (s * 0.632, 0.292, 0.056), (s * 0.603, 0.272, 0.056), (s * 0.594, 0.215, 0.046), (s * 0.592, 0.120, 0.026), (s * 0.592, 0.020, 0.006), (s * 0.594, -0.080, -0.008), (s * 0.600, -0.130, -0.014)], 0.010)
    loop = sweep(path, box2(0.0300, 0.0420, 0.0110, 6), up=(0, 0, 1), mat="C_Skin")
    k = np.array(path) + (0, 0, 0.0211)
    seam = np.array([(p[0] + s * 0.0085, p[1], p[2]) for p in k[14:-4]])
    welt = pipe(seam, 0.0011, 8, mat="C_Skin", up=(0, 0, 1)) if len(seam) > 3 else None
    rest = loft([[(s * 0.668, y, h - 0.004), (s * (0.590 + e), y, h), (s * (0.597 + e), y, h - 0.056), (s * 0.668, y, h - 0.088)] for y, h, e in ((-0.075, -0.004, 0.0), (-0.140, 0.004, 0.0), (-0.300, 0.004, 0.002), (-0.440, 0.0, 0.010), (-0.505, -0.006, 0.034), (-0.520, -0.012, 0.058))],
                [0, 0.017, 0.022, 0], 0.009, ABOVE).lifted(wave(0.0006, 0.10, 35))
    car.add(node, loop + (welt or loop.move(9)) + rest.sheet(0.013, "C_Skin"), 0.034)
    paddle = plate(rounded([(-0.0170, -0.036), (0.0170, -0.036), (0.0150, 0.036), (-0.0150, 0.036)], 0.005), 0.0075, 0.0022, mat="C_Steel").tint(0.85, 0.74, 0.60)
    car.add(node, paddle.at(frame((s * 0.628, 0.205, 0.064), (-s * 0.55, -0.15, 1.0), (0, 1, 0.1))) + pipe(np.array([(s * 0.664, 0.180, 0.050), (s * 0.640, 0.180, 0.054), (s * 0.628, 0.183, 0.058)]), 0.0055, 14, mat="C_Plastic", up=(0, 0, 1)), 0.012)


# --- roof, posts, floor --------------------------------------------------------------------------------------------------------------------------------------------------------
def roof():
    xs, ys = np.linspace(-0.505, 0.505, 27), np.linspace(-0.055, -1.330, 26)
    grid = np.array([[(x, y, 0.45) for y in ys] for x in xs])
    skin = car.shell.lining(grid, (0, 0, 1), 0.026, smooth=6)
    skin = skin.lifted(wave(0.0010, 0.30, 41))
    car.add("Cabin_Roof", panel(skin, skin.whole(0.001, 0.02), (), 0.001, 0.004, 0.036, mat="C_Lining"), 0.085)
    # The header over the windscreen.
    X_ = np.linspace(-0.500, 0.500, 25)
    edge = lambda x: (0.034 - 0.075 * abs(x) ** 2.0 - 0.012 * float(ease(abs(x), 0.43, 0.50)), 0.6455 - 0.070 * abs(x) ** 2.2 - 0.012 * float(ease(abs(x), 0.43, 0.50)))
    cage = [[(x, edge(x)[0] + 0.006, edge(x)[1] + 0.002), (x, edge(x)[0] - 0.006, edge(x)[1] - 0.012), (x, edge(x)[0] - 0.055, edge(x)[1] - 0.004), (x, edge(x)[0] - 0.098, edge(x)[1] + 0.014)] for x in X_]
    head = loft(cage, [0, 0.008, 0.03, 0], 0.010, (0, -0.6, 0.2)).lifted(wave(0.0004, 0.12, 42))
    car.add("Cabin_Roof", panel(head, head.whole(0.001, 0.004), (), 0.001, 0.004, 0.019, mat="C_Lining"), 0.045)
    lamp_ = plate(box2(0.105, 0.052, 0.010), 0.012, 0.003, mat="C_Plastic").at(frame((0, -0.120, 0.6445), (0, 0, -1), (0, -1, 0))) + plate(box2(0.060, 0.036, 0.006), 0.004, 0.0015, mat="C_Legend").at(frame((0.012, -0.120, 0.6420), (0, 0, -1), (0, -1, 0)))
    car.add("Cabin_Roof", lamp_)
    # Along the doors: a cloth rail, the opening's rubber.
    for s in (-1, 1):
        y = np.linspace(-0.030, -1.280, 26)
        h = np.interp(-y, [0.03, 0.10, 0.25, 0.55, 1.28], [0.598, 0.612, 0.623, 0.634, 0.640])
        cage = [[(s * 0.5270, a, b + 0.001), (s * 0.5130, a, b - 0.006), (s * 0.4880, a, b + 0.010), (s * 0.4500, a, b + 0.034)] for a, b in zip(y, h)]
        rail = loft(cage, [0, 0.008, 0.03, 0], 0.012, (0, -0.4, 0.2)).lifted(wave(0.0005, 0.12, 43))
        car.add("Cabin_Roof", panel(rail, rail.whole(0.001, 0.003), (), 0.001, 0.003, 0.024, mat="C_Lining"), 0.060)
        n = np.tile(unit((-s * 0.75, 0, -0.65)), (len(y) - 11, 1))
        car.add("Cabin_Roof", bulb(np.c_[np.full(len(y) - 11, s * 0.5245), y[1:-10], h[1:-10] - 0.002], n, 0.0068, 0.020), 0.045)
        # The post between the doors, its belt.
        zs = np.array([0.655, 0.600, 0.480, 0.340, 0.240, 0.120, 0.0, -0.150, -0.300])
        out = np.interp(-zs, [-0.655, -0.60, -0.50, -0.40, -0.30, -0.24, 0.30], [0.505, 0.524, 0.572, 0.620, 0.664, 0.690, 0.690])
        cage = [[(s * o_, -0.548, h_), (s * (o_ - 0.018), -0.556, h_), (s * (o_ - 0.022), -0.640, h_), (s * o_, -0.650, h_)] for o_, h_ in zip(out, zs)]
        post = loft(cage, [0, 0.008, 0.010, 0], 0.012, (0, -0.4, 0.2)).lifted(wave(0.0004, 0.12, 44))
        car.add("Cabin_Roof", panel(post, post.whole(0.001, 0.003), (), 0.001, 0.003, 0.026, mat="C_Skin"), 0.062)
        up_, down = np.array([s * 0.545, -0.592, 0.475]), np.array([s * 0.640, -0.585, -0.240])
        belt = sweep(dense(np.array([up_, down]), 0.03), box2(0.0470, 0.0014, 0.0005, 2), up=(-s, 0, 0.1), mat="C_Belt")
        ear = plate(rounded([(-0.030, -0.018), (0.030, -0.018), (0.022, 0.018), (-0.022, 0.018)], 0.006), 0.009, 0.0025, mat="C_Plastic").at(frame(up_ + (-s * 0.006, 0, 0.004), (-s, 0, -0.25), (0, 0, 1)))
        car.add("Cabin_Roof", belt + ear, 0.070)
    for s in (-1, 1):                                                                 # the sun visors, folded up: they need the whole roof over them
        visor_under(car, "Cabin_Roof", s * 0.108, s * 0.456, -0.176, -0.030, 0.017, rod="C_Plastic", seed=5 + s)


def floor():
    prof = [(-0.92, -0.290, -0.13), (-0.70, -0.335, -0.15), (-0.30, -0.335, -0.15), (0.10, -0.335, -0.150), (0.28, -0.330, -0.160), (0.40, -0.265, -0.150), (0.50, -0.110, -0.100), (0.560, 0.060, 0.070), (0.580, 0.200, 0.205)]
    side = lambda z: min(z + 0.095, max(z, 0.155) + 0.002)                             # its raised sides end under the dash: higher, they stood as a thorn in the windscreen's corners
    cage = [[(-0.692, y, side(z)), (-0.664, y, z), (-0.128, y, z), (-0.106, y, t), (0.106, y, t), (0.128, y, z), (0.664, y, z), (0.692, y, side(z))] for y, z, t in prof]
    skin = loft(cage, [0, 0.03, 0.035, 0.03, 0.03, 0.035, 0.03, 0], 0.016, ABOVE).lifted(wave(0.0016, 0.18, 51))
    car.add("Cabin_Floor", skin.sheet(0.030, "C_Carpet"), 0.080)
    for s in (-1, 1):
        sill = loft([[(s * (0.702 - k_), y, -0.335), (s * (0.728 - k_), y, -0.232), (s * (0.672 - k_), y, -0.232), (s * (0.655 - k_), y, -0.332)] for y in np.linspace(0.50, -1.10, 14) for k_ in (0.040 * float(ease(y, 0.25, 0.48)),)], [0, 0.006, 0.010, 0], 0.014, ABOVE)
        car.add("Cabin_Floor", panel(sill, sill.whole(0.001, 0.003), (), 0.001, 0.003, 0.035, mat="C_Plastic"), 0.090)
        mat_ = skin.lifted(Lift(lambda uv: 0.0045 + 0 * uv[:, 0]), wave(0.0012, 0.15, 52 + s))
        o = np.array([skin.drop([(s * 0.395 + a, b, 0.2)])[0] for a, b in dense(rounded([(-0.225, -0.250), (0.225, -0.250), (0.215, 0.235), (-0.170, 0.235)], 0.035), 0.03, True)])
        car.add("Cabin_Floor", panel(mat_, o if area2(o) > 0 else o[::-1], (), 0.0030, 0.005, 0.032, mat="C_Carpet").tint(0.75), 0.080)
    # Aluminium pedals with their dots of rubber.
    for x, h, w_ in ((X - 0.085, -0.150, 0.052), (X + 0.012, -0.150, 0.058), (X + 0.098, -0.170, 0.046)):
        F = frame((x, 0.360, h), (0, -1.0, 0.42), (0, 0.42, 1.0))
        dots = [circle(0.0038, 16, a, b) for a in (-0.012, 0.012) for b in (-0.024, -0.008, 0.008, 0.024)]
        car.add("Cabin_Floor", (plate(box2(w_, 0.076, 0.010), 0.004, 0.0012, dots, mat="C_Steel") + sheet2(box2(w_ - 0.004, 0.070), mat="C_Rubber", z=-0.0046)).at(F) + pipe(np.array([(x, 0.366, h), (x, 0.440, h + 0.080), (x, 0.470, h + 0.220)]), 0.0075, 12, mat="C_Plastic", up=(1, 0, 0)), 0.08)


# --- seats -----------------------------------------------------------------------------------------------------------------------------------------------------------------------
def pierced():
    """The seats' middle: suede with rows of slanting holes, drawn into the suede's own tile."""
    code = """
import json, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
folder = sys.argv[1]; row = json.load(open(folder + "/surfaces.json", encoding="utf-8"))["alcantara"]; N = 2048
base, orm, normal = (Image.open(folder + "/" + row[k]).convert("RGB").resize((N, N), Image.LANCZOS) for k in ("base", "orm", "normal"))
S = 2; m = Image.new("L", (N * S, N * S), 0); d = ImageDraw.Draw(m); k = N * S / 36
stamp = Image.new("L", (96, 96), 0); ImageDraw.Draw(stamp).ellipse([48 - 21, 48 - 12, 48 + 21, 48 + 12], fill=255); stamp = stamp.rotate(32, Image.BICUBIC)
for j in range(72):
    for i in range(37):
        x, y = (i + 0.5 * (j % 2)) * k, (j + 0.5) * k / 2
        for ox in (0, -N * S):
            m.paste(255, (int(x + ox) - 48, int(y) - 48), stamp)
m = m.resize((N, N), Image.LANCZOS)
h = np.asarray(m.filter(ImageFilter.GaussianBlur(1.6)), np.float32) / 255; soft = np.asarray(m.filter(ImageFilter.GaussianBlur(5)), np.float32) / 255
a = np.asarray(base, np.float32) * (1 - 0.86 * h[..., None]) * (1 - 0.18 * soft[..., None])
o = np.asarray(orm, np.float32).copy(); o[..., 0] *= 1 - 0.75 * h
n = np.asarray(normal, np.float32) / 127.5 - 1; gx = (np.roll(h, 1, 1) - np.roll(h, -1, 1)) * -1.6; gy = (np.roll(h, 1, 0) - np.roll(h, -1, 0)) * -1.6
n[..., 0] -= gx; n[..., 1] += gy; n /= np.linalg.norm(n, axis=2, keepdims=True)
for name, q in (("BC", a), ("ORM", o), ("N", (n + 1) * 127.5)):
    Image.fromarray(q.clip(0, 255).astype(np.uint8)).save(folder + "/Textures/five_pierced_" + name + ".jpg", quality=93, subsampling=0)
print("mean", float((np.asarray(Image.fromarray(a.clip(0, 255).astype(np.uint8)), np.float32).mean() / 255) ** 2.2))
"""
    file = os.path.join(car.work, "pierced.py")
    open(file, "w", encoding="utf-8").write(code)
    done = subprocess.run([shutil.which("python") or "python", file, CABIN.replace("\\", "/")], capture_output=True, text=True)
    if done.returncode:
        raise RuntimeError(done.stderr)
    old = car.table["alcantara"]
    add_surfaces({"five_pierced": {**{k: v for k, v in old.items() if k not in ("base", "orm", "normal")}, "base": "Textures/five_pierced_BC.jpg", "orm": "Textures/five_pierced_ORM.jpg", "normal": "Textures/five_pierced_N.jpg"}})
    car.material("C_Pierced", "five_pierced", (0.255, 0.222, 0.178))


def cushioned(skin, cuts, ends, seams, seed):
    """A seat's cover: middle and two bolsters sewn together along v = cuts, cross seams with two red rows, piping in the joints."""
    (a, b), (u0, u1) = cuts, ends
    made = []
    skin = skin.lifted(wave(0.0016, 0.16, seed), wave(0.0005, 0.05, seed + 1))
    cross = [np.array([(u, a + 0.004), (u, b - 0.004)]) for u in seams]
    middle = skin.lifted(*[groove(c, 0.0042, 0.0060) for c in cross])
    made.append(panel(middle, rect(u0, a + 0.0006, u1, b - 0.0006, 0.006), (), 0.0040, 0.012, 0.017, mat="C_Pierced"))
    made.append(Geo.join([stitches(middle, c, 0.0078, 0.0056, 0.0009, 0.0075, seed=seed + i).tint(9.0, 1.1, 0.9) for i, c in enumerate(cross)]))
    for lo, hi in ((0.002, a - 0.0006), (b + 0.0006, skin.V - 0.002)):
        made.append(panel(skin, rect(u0, lo, u1, hi, 0.006), (), 0.0040, 0.012, 0.019, mat="C_Suede").shift_uv(lo, 0.03))
    for v in (a, b):
        made.append(pipe(skin.at(np.array([(u, v) for u in np.linspace(u0 + 0.01, u1 - 0.01, 50)]), 0.0002), 0.0024, 8, mat="C_Suede", up=(1, 0, 0)).tint(0.8))
    return Geo.join(made)


def seat(s):
    """A Recaro: deep bolsters, a separate headrest."""
    O = np.array([s * 0.325, -0.375, -0.140])
    # The cushion: cross-sections from its front edge (rolled under) to the back, left to right.
    rows = []
    for y, z, b, w in ((0.365, -0.110, 0.004, 0.235), (0.372, -0.050, 0.010, 0.242), (0.352, 0.006, 0.020, 0.248), (0.300, 0.030, 0.036, 0.252), (0.200, 0.022, 0.058, 0.256), (0.080, 0.004, 0.070, 0.258), (-0.040, -0.014, 0.070, 0.256), (-0.100, -0.020, 0.060, 0.250)):
        rows.append([(-w - 0.012, y, z - 0.085), (-w, y, z + b * 0.75), (-w + 0.050, y, z + b), (-0.148, y, z + 0.004), (0.0, y, z - 0.004), (0.148, y, z + 0.004), (w - 0.050, y, z + b), (w, y, z + b * 0.75), (w + 0.012, y, z - 0.085)])
    c = np.array(rows) + O
    skin = loft(c, [0, 0.030, 0.034, 0.030, 0.2, 0.030, 0.034, 0.030, 0], 0.012, ABOVE)
    find = lambda x, y, z: skin.find(O + (x, y, z))
    cuts = sorted((find(-0.150, 0.10, 0.012)[1], find(0.150, 0.10, 0.012)[1]))
    seams = [find(0.0, y, z)[0] for y, z in ((0.215, 0.020), (0.105, 0.004), (0.010, -0.010))]
    car.add("Cabin_Seats", cushioned(skin, cuts, (0.003, skin.U - 0.003), seams, 60 + s), 0.044)
    # The back: cross-sections from the hips up.
    rows = []
    for h, y, b, w in ((0.020, -0.130, 0.052, 0.245), (0.090, -0.148, 0.074, 0.262), (0.200, -0.180, 0.094, 0.272), (0.310, -0.222, 0.092, 0.268), (0.400, -0.262, 0.066, 0.246), (0.470, -0.296, 0.040, 0.214), (0.535, -0.328, 0.022, 0.180), (0.565, -0.350, 0.004, 0.160), (0.570, -0.392, -0.012, 0.150)):
        rows.append([(w + 0.006, y - 0.060, h), (w, y + b * 0.70, h), (w - 0.046, y + b, h), (0.140 - 0.05 * max(h - 0.40, 0) / 0.17, y + 0.004, h), (0.0, y - 0.004, h), (-0.140 + 0.05 * max(h - 0.40, 0) / 0.17, y + 0.004, h), (-w + 0.046, y + b, h), (-w, y + b * 0.70, h), (-w - 0.006, y - 0.060, h)])
    c = np.array(rows) + O
    skin = loft(c, [0, 0.030, 0.036, 0.034, 0.2, 0.034, 0.036, 0.030, 0], 0.012, (O[0], 2.5, 0.4))
    cuts = sorted((find_v(skin, O + (-0.142, -0.176, 0.200)), find_v(skin, O + (0.142, -0.176, 0.200))))
    seams = [skin.find(O + (0.0, y, h))[0] for h, y in ((0.120, -0.160), (0.225, -0.192), (0.330, -0.234), (0.430, -0.278))]
    car.add("Cabin_Seats", cushioned(skin, cuts, (0.003, skin.U - 0.003), seams, 70 + s), 0.044)
    # Its shell behind, the headrest on two rods, the base.
    rows = [[(-w, y0, h), (-w + 0.004, y1, h), (w - 0.004, y1, h), (w, y0, h)] for h, y0, y1, w in ((-0.060, -0.165, -0.225, 0.235), (0.090, -0.206, -0.268, 0.268), (0.250, -0.255, -0.330, 0.278), (0.400, -0.320, -0.385, 0.252), (0.500, -0.368, -0.420, 0.206), (0.566, -0.390, -0.432, 0.152), (0.578, -0.386, -0.402, 0.146))]
    shell = loft(np.array(rows) + O, [0, 0.035, 0.035, 0], 0.014, (O[0], -2.5, 0.3)).lifted(wave(0.0012, 0.2, 75))
    car.add("Cabin_Seats", shell.sheet(0.024, "C_Carpet") + shell.lifted(Lift(lambda uv: -0.003 + 0 * uv[:, 0])).sheet(0.05, "C_Carpet").flip(), 0.06)
    H = frame(O + (0, -0.352, 0.655), (0, 1, 0.12), (0, -0.12, 1))
    head = slab(rounded([(-0.125, -0.070), (0.125, -0.070), (0.108, 0.078), (-0.108, 0.078)], 0.040, True, 8), -0.045, 0.045, 0.026).mesh(0.0064, "C_Suede")
    rods = Geo.join([pipe(np.array([(x, -0.170, -0.004), (x, -0.110, -0.004), (x, -0.050, -0.004)]), 0.0060, 10, mat="C_Steel", up=(0, 0, 1)) for x in (-0.055, 0.055)])
    car.add("Cabin_Seats", (head + rods).at(H), 0.05)
    for e in (-1, 1):
        side = plate(rounded([(-0.255, -0.075), (0.235, -0.060), (0.300, 0.010), (0.250, 0.030), (-0.200, 0.020), (-0.262, 0.0)], 0.022), 0.022, 0.006, step=0.05, mat="C_Plastic").at(frame(O + (e * 0.262, 0.085, -0.105), (e, 0, 0), (0, 0, 1)) if e > 0 else frame(O + (e * 0.262, 0.085, -0.105), (e, 0, 0), (0, 0, 1)) @ np.diag([-1.0, 1, 1, 1]))
        wheel_ = lathe(bent([(0.026, 0.0), (0.0255, 0.018), (0.0, 0.020)], 0.002, 3), 40, mat="C_Plastic").at(frame(O + (e * 0.272, -0.125, -0.050), (e, 0, 0), (0, 0, 1)))
        car.add("Cabin_Seats", side + wheel_, 0.07)
        car.add("Cabin_Seats", sweep(np.array([(O[0] + e * 0.205, y, -0.318) for y in (-0.60, -0.40, -0.20, 0.0)]), box2(0.036, 0.030, 0.003, 1), up=(0, 0, 1), mat="C_Steel").tint(0.35), 0.1)
    buckle = sweep(np.array([O + (-s * 0.268, -0.09, -0.110), O + (-s * 0.274, -0.07, 0.0), O + (-s * 0.276, -0.06, 0.060)]), box2(0.030, 0.012, 0.003), up=(0, 1, 0), mat="C_Plastic") + block(0.016, 0.020, 0.004, 0.002, 0.001, mat="C_Legend").tint(1.0, 0.06, 0.03).at(frame(O + (-s * 0.276, -0.054, 0.058), (0, 0.25, 1), (0, 1, 0)))
    car.add("Cabin_Seats", buckle, 0.02)


def find_v(skin, p):
    return skin.find(p)[1]


def rear_bench():
    line = [(-0.735, -0.240), (-0.722, -0.110), (-0.780, -0.085), (-0.980, -0.112), (-1.150, -0.128), (-1.195, -0.080), (-1.260, 0.130), (-1.335, 0.330), (-1.365, 0.375), (-1.420, 0.372)]
    cage = [[(x, y - 0.02 * abs(x) ** 2, z + (0.012 if 0.22 < abs(x) < 0.45 else 0.020) * (1 if 1 < i < 8 else 0)) for i, (y, z) in enumerate(line)] for x in (-0.655, -0.600, -0.450, -0.300, -0.100, 0.100, 0.300, 0.450, 0.600, 0.655)]
    skin = loft(cage, [0, 0.03, 0.05, 0.3, 0.05, 0.03, 0.3, 0.03, 0.025, 0], 0.016, ABOVE).lifted(wave(0.0022, 0.2, 81))
    u = [skin.find((x, -0.98, -0.10))[0] for x in (-0.150, 0.150)]
    skin = skin.lifted(*[groove(np.array([(k, 0.05), (k, skin.V - 0.06)]), 0.005, 0.007) for k in u])
    car.add("Cabin_Seats", panel(skin, skin.whole(0.002, 0.004), (), 0.002, 0.004, 0.026, mat="C_Suede"), 0.065)
    shelf_ = loft([[(x, -1.405, 0.330), (x, -1.418, 0.352), (x, -1.900, 0.345), (x, -1.905, 0.300)] for x in np.linspace(-0.640, 0.640, 9)], [0, 0.008, 0.010, 0], 0.016, ABOVE).lifted(wave(0.001, 0.2, 83))
    car.add("Cabin_Floor", panel(shelf_, shelf_.whole(0.002, 0.004), (), 0.001, 0.003, 0.045, mat="C_Carpet"), 0.11)
    for s in (-1, 1):                                                                 # the rear doors' cards
        z = lambda y: 0.262 + 0.004 * (-(y + 0.60))
        cage = [[(s * 0.700, y, z(y)), (s * 0.660, y, z(y) + 0.001), (s * 0.656, y, z(y) - 0.10), (s * 0.660, y, -0.060), (s * 0.668, y, -0.285)] for y in np.linspace(-0.640, -1.480, 14)]
        card = loft(cage, [0, 0.016, 0.02, 0.05, 0], 0.014, ABOVE).lifted(wave(0.0007, 0.15, 84))
        cut = card.find((s * 0.657, -1.0, 0.155))[1]
        for lo, hi, m in ((0.002, cut - 0.0005, 0), (cut + 0.0005, card.V - 0.002, 1)):
            high_ = card.at([[card.U / 2, (lo + hi) / 2]])[0][2] > 0.15
            car.add("Cabin_Door_L" if s < 0 else "Cabin_Door_R", panel(card, rect(0.002, lo, card.U - 0.002, hi, 0.003), (), 0.0014, 0.006, 0.030, mat="C_Skin" if high_ else "C_Suede"), 0.070)


if "count" in sys.argv:                                         # which function spends how many triangles
    import inspect
    _add, _spent = car.add, {}

    def _counted(node, geo, *a, **k):
        f = inspect.stack()[1]
        key = f"{f.function}:{f.lineno} {node}"
        _spent[key] = _spent.get(key, 0) + len(geo.split(k.get("size", a[0] if a else 0.015)).T)
        return _add(node, geo, *a, **k)
    car.add = _counted


def build():
    dash()
    place = frame_and_middle()
    instruments()
    oil_dials(place)
    shelf()
    car.steering(W, wheel())
    column()
    rear_mirror()
    for s in (-1, 1):
        pillar(s)
        door_top(s)
        door_card(s)
    stack()
    console()
    roof()
    floor()
    pierced()
    for s in (-1, 1):
        seat(s)
    rear_bench()


build()
if "count" in sys.argv:
    log(f"{sum(_spent.values())} triangles without the wheel and the needles")
    for k, v in sorted(_spent.items(), key=lambda q: -q[1])[:45]:
        log(f"{v:8} {k}")
    sys.exit()
car.sees({n: (shifted(FC, *p, -0.003), r) for n, p, r in [(n, PLACES[n], 0.040 if n in ("speed", "revs") else 0.020) for n in PLACES]})
car.slice(x=X, name="new", low=(-0.4, -0.35), high=(0.8, 0.75))
car.slice(z=0.25, name="plan", low=(-0.8, -0.65), high=(0.8, 0.7))
tuck(car, nodes="Cabin_Roof", only=[((-0.56, -0.06, 0.60), (0.56, 0.06, 0.67))], more="^detail_1$")      # the lining's rear edge over the paint and the window's border
car.finish(occlusion=not QUICK, windows=1.0, floor=0.12)
