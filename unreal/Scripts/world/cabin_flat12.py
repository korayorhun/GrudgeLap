"""The flat12's cabin (Ferrari Testarossa, 1984-91), from photographs: the places of its parts are measured in two of them (both cameras solved over 40 points seen in both; the car's own body gives the
scale and the frame). Black dash, binnacle, pillars and door caps; tan leather below the dash's crease, on doors, console and seats.

blender --background --factory-startup --python cabin_flat12.py [-- quick] [only=dash,doors]     (quick: no occlusion)"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cabin_lib import *  # noqa: E402,F403
from cabin_lib import _well  # noqa: E402
from cabin_tuck import tuck  # noqa: E402

QUICK = "quick" in sys.argv
ONLY = [a[5:].split(",") for a in sys.argv if a.startswith("only=")]
car = start("flat12")
car.drop(node="interior|leather|grip_17|shift_lever")                      # the whole old cabin (a Lotus Esprit's)
car.drop(node="Object_53", low=(-0.47, 0.66, -0.2995), high=(0.47, 1.10, 0.16))   # the back of the luggage tub, which stands where the feet go
car.drop(node="Object_53", low=(-0.42, -0.90, -0.392), high=(0.42, 0.76, -0.2995))   # two chassis tubes above the floor pan
car.drop(node="Object_53", low=(-0.42, 0.90, -0.392), high=(0.42, 0.95, -0.2995))    # their front ends, which came through the mats
car.drop(node="Object_53", low=(-0.47, 1.10, -0.300), high=(0.47, 1.25, 0.16))    # the tub's sides, in front of the toe board
car.drop(node="Object_68", low=(-0.66, -1.00, -0.15), high=(0.66, -0.50, 0.09))   # two pipes of the engine's that came through the wall behind the seats
car.drop(node="Object_8|Object_12", low=(-0.64, -0.80, -0.32), high=(0.64, 0.80, -0.04))   # the inner ends of the strakes, which stick out of the doors into the cabin
car.drop(node="^Object_(96|98)$")                                          # the old wipers, bent rods without a blade: wipers()

car.material("C_Wheel", "leather_wheel", 0.031)
car.material("C_Spoke", "metal_satin", 0.032, rough=1.20, metal=0)
car.material("C_Gloss", "gloss_black", 0.030)
car.material("C_Thread", "thread", (0.42, 0.41, 0.37))
car.material("C_Hood", "leather_fine", 0.032, rough=1.08)
car.material("C_Pillar", "plastic_fine", 0.032, rough=1.3, bump=0.6, specular=0.04)   # the pillars' trims, seen edge-on against the light, where even a dull skin's sheen makes brown bars of them at dusk
car.material("C_Shroud", "plastic_fine", 0.034, rough=1.1, bump=1.2)
car.material("C_Face", "plastic_fine", 0.042, rough=1.0, bump=0.5)
car.material("C_Mirror", "plastic_fine", 0.032, rough=0.85, bump=0.4)
car.material("C_Tan", "leather_fine", (0.40, 0.205, 0.095), rough=1.0)
car.material("C_Seam", "thread", 0.13)                                      # black thread, light where it catches the sun
car.material("C_TanSeam", "thread", (0.46, 0.27, 0.14))

X = -0.38                                                      # the driver's middle
W = frame((X, 0.505, 0.170), (0, -0.932, 0.362))               # the wheel's hub, z up the column
F = frame((X, 0.750, 0.180), (0, -0.950, 0.310))               # the instruments' plate
DIAL, SMALL, APART = 0.0570, 0.0225, 0.098                     # the dials' radii and the big ones' distance from the middle


def horse(size, x=0.0, y=0.0):
    """A plain rearing horse (outlines, size = half its height)."""
    limbs = [([(-0.42, 0.74), (-0.30, 0.82), (-0.16, 0.90)], [0.10, 0.13, 0.20]), ([(-0.14, 0.94), (-0.10, 1.04)], [0.09, 0.02]),
             ([(-0.16, 0.90), (0.00, 0.84), (0.06, 0.64), (0.06, 0.42), (0.12, 0.20)], [0.17, 0.22, 0.27, 0.32, 0.37]),
             ([(0.02, 0.36), (0.16, 0.10), (0.34, -0.16), (0.42, -0.36)], [0.28, 0.37, 0.33, 0.30]),
             ([(-0.02, 0.28), (-0.28, 0.36), (-0.52, 0.28)], [0.18, 0.12, 0.075]), ([(-0.52, 0.29), (-0.60, 0.10), (-0.68, 0.02)], [0.075, 0.055, 0.075]),
             ([(0.02, 0.14), (-0.24, 0.08), (-0.40, -0.06)], [0.17, 0.11, 0.07]), ([(-0.40, -0.05), (-0.36, -0.24), (-0.43, -0.34)], [0.07, 0.055, 0.075]),
             ([(0.42, -0.32), (0.30, -0.56), (0.37, -0.74), (0.18, -0.97)], [0.30, 0.15, 0.09, 0.065]), ([(0.18, -0.96), (0.06, -1.00)], [0.08, 0.07]),
             ([(0.36, -0.36), (0.10, -0.50), (-0.04, -0.57)], [0.24, 0.12, 0.07]), ([(-0.04, -0.56), (-0.22, -0.50), (-0.33, -0.55)], [0.07, 0.055, 0.075]),
             ([(0.50, -0.20), (0.70, -0.14), (0.79, 0.10), (0.73, 0.34), (0.83, 0.54)], [0.08, 0.11, 0.13, 0.11, 0.03])]
    return [stroke2(np.array(p) * size + (x, y), np.array(w) * size) for p, w in limbs]


# --- the steering wheel: 365 mm, three black spokes, black leather with a light seam ------------------------------------------------------------------------------------------
def wheel():
    arms, reach = (10.0, 170.0, 270.0), 0.113
    leather, _ = rim(0.1825, 0.0152, 0.0142, [Stub(a, reach, 0.0310, 0.0100, 0.024, -0.0045) for a in arms], seam=38.0, thread=0.00072, pitch=0.0049, seed=4)
    hz = -0.0145                                                # the hub plate's front
    metal = spokes([(a, reach + 0.012, 0.0400 if a != 270 else 0.0420, 0.0272) for a in arms], 0.0400, 0.020, 0.0050, 0.0008, 0.0125, -0.0020)
    ring = lathe(bent([(0.0430, hz - 0.004), (0.0430, hz + 0.0085), (0.0385, hz + 0.0128), (0.0318, hz + 0.0132), (0.0300, hz + 0.0085), (0.0300, hz + 0.004)], [0, 0.0045, 0.006, 0.0022, 0.001, 0], 6), 120, mat="C_Wheel")
    horn = lathe(bent([(0.0297, hz + 0.004), (0.0297, hz + 0.0106), (0.0268, hz + 0.0122), (0.0262, hz + 0.0112), (0.0254, hz + 0.0122), (0.0229, hz + 0.0128), (0.0225, hz + 0.0110)], [0, 0.0012, 0.0008, 0.0004, 0.0008, 0.0005, 0], 4), 120, mat="C_Gloss")
    bright = lathe(bent([(0.0225, hz + 0.011), (0.0224, hz + 0.0134), (0.0217, hz + 0.0134), (0.0216, hz + 0.012)], 0.0003, 3), 96, mat="C_Chrome")
    badge = Picture(car, "badge", 0.0436, 0.0436, 1024, "#f0c000", 0.10)
    for o in horse(0.0168, 0.0003, -0.0003):
        badge.shape(o, "#0c0a08")
    badge.done()
    disc = badge.face(circle(0.0217, 96)).split(0.003)
    disc = disc.map(lambda P: P + np.stack([0 * P[:, 0], 0 * P[:, 0], hz + 0.0128 + 0.0016 * (1 - (np.hypot(P[:, 0], P[:, 1]) / 0.0217) ** 2)], 1))
    mark = icon("horn", 0.0046).tint(1.0, 0.72, 0.03).move(0, 0.0243, hz + 0.0129)
    collar = lathe(bent([(0.0420, -0.075), (0.0420, -0.032), (0.0375, hz - 0.005)], 0.004), 72, mat="C_Shroud")
    hands = leather
    for a in (35, 145):
        hands = hands.worn((0.167 * math.cos(math.radians(a)), 0.167 * math.sin(math.radians(a)), 0.010), 0.045, 1.2)
    return hands + metal + ring + horn + bright + disc + mark + collar


# --- the binnacle -------------------------------------------------------------------------------------------------------------------------------------------------------------
def opening():
    """The hood's inner edge from the bottom's middle round to the right: (across, up) in the lip's plane."""
    return dense(rounded([(0.0, -0.077), (0.207, -0.077), (0.186, 0.078), (-0.186, 0.078), (-0.207, -0.077)], [0, 0.020, 0.034, 0.034, 0.020], True, 8), 0.010, True)


def hood():
    o = opening()
    L = frame((X, 0.682, 0.1920), (0, -0.993, -0.115))           # the lip's plane: its top leans to the driver
    n = outward(o)
    p = L[:3, 3] + o[:, :1] * L[:3, 0] + o[:, 1:] * L[:3, 1]
    out = n[:, :1] * L[:3, 0] + n[:, 1:] * L[:3, 1]
    up, side = np.clip(n[:, 1], 0, 1), np.clip(-n[:, 1], 0, 1)
    top, low = (up * up * (3 - 2 * up))[:, None], (side * side * (3 - 2 * side))[:, None]
    flank = 1 - top - low
    ahead, z = np.array([0.0, 1.0, 0.0]), np.array([0.0, 0.0, 1.0])
    inner = p - out * 0.004
    t = ((F[:3, 3] - F[:3, 2] * 0.004 - inner) @ F[:3, 2]) / (ahead @ F[:3, 2])
    deep = inner + ahead * t[:, None]
    lip = p + out * (0.022 * top + 0.024 * flank + 0.012 * low) + ahead * 0.003
    mid = p + out * (0.013 * top + 0.034 * flank + 0.016 * low) + ahead * (0.105 * top + 0.10 * flank + 0.045 * low) - z * (0.004 * top + 0.020 * flank)
    far = p + out * (0.010 * top + 0.050 * flank + 0.016 * low) + ahead * (0.30 * top + 0.24 * flank + 0.08 * low) - z * (0.115 * top + 0.075 * flank)
    skin = loft(np.stack([deep, p, lip, mid, far], 1), [0, 0.0045, 0.0100, 0.050, 0], 0.008, ABOVE, closed=True)
    # The seam runs round the lip from corner to corner; the lower lip has none.
    a, b = skin.find(lip[int(np.argmin(np.hypot(*(o - (0.205, -0.055)).T)))]), skin.find(lip[int(np.argmin(np.hypot(*(o - (-0.205, -0.055)).T)))])
    seam = a[1] + math.copysign(0.030, a[1] - skin.find(p[0])[1])
    line = np.array([(min(a[0], b[0]), seam), (max(a[0], b[0]), seam)])
    skin = skin.lifted(groove(line, 0.0011, 0.0016), wave(0.0004, 0.14, 3, skin.U))
    v = skin.rows(1, 0.009)
    v = np.unique(np.r_[v[np.abs(v - seam) > 0.0085], seam + np.array([-0.0080, -0.0055, -0.0035, -0.002, -0.001, 0, 0.001, 0.002, 0.0035, 0.0055, 0.0080])])
    edge = skin.find(p[len(p) // 4])[1]
    way = math.copysign(1, seam - edge)
    cut = v[np.argmin(np.abs(v - (edge - way * 0.012)))]
    inside_, outside_ = (v[v <= cut], v[v >= cut]) if way > 0 else (v[v >= cut], v[v <= cut])
    u = skin.rows(0, 0.009)
    thread = stitches(skin, line, 0.0056, 0.0040, 0.0007, 0.0095, 5, seed=2, mat="C_Seam")
    return skin.sheet(mat="C_Tunnel", u=u, v=inside_) + skin.sheet(mat="C_Hood", u=u, v=outside_) + thread, deep


def plates(deep):
    """The instruments' plate: four pieces with a hair's gap, wells for the dials."""
    whole = into(F, deep)[:, :2]
    whole = offset(whole if area2(whole) > 0 else whole[::-1], -0.0004)
    side, half = 0.0345, 0.0004
    P = Plane(F, [wave(0.0002, 0.1, 9)])
    made = []
    for s in (-1, 1):
        made.append(panel(P, clip2(whole, (s * (side + half), 0), (s, 0)), [Hole(circle(DIAL, 120, s * APART, 0), 0.0105, 0.0010, wall="C_Tunnel", arc=4)], 0.0006, 0.004, 0.012, mat="C_Face"))
    middle = clip2(clip2(whole, (-side + half, 0), (1, 0)), (side - half, 0), (-1, 0))
    for s in (-1, 1):
        made.append(panel(P, clip2(middle, (0, 0.0008 + s * half), (0, s)), [Hole(circle(SMALL, 80, 0, 0.0008 + s * 0.0285), 0.0085, 0.0008, wall="C_Tunnel", arc=4)], 0.0006, 0.004, 0.012, mat="C_Face"))
    back = sheet2(offset(whole, 0.003), mat="C_Tunnel", z=-0.0125).at(F)
    return Geo.join(made) + back


ORANGE, RED, PALE, FACE = "#ff7c33", "#f03a22", "#b5ab98", "#0b0b0c"
SPEED, REVS, SWAY = swing(0, 320, -126, 126), swing(0, 100, -126, 126), 43.0
WATER, OIL = swing(60, 120, -SWAY, SWAY), swing(0, 10, -SWAY, SWAY)


def dials():
    """All four faces in one picture; returns their Geo in the plate's frame and the scales."""
    d = Picture(car, "dials", 0.320, 0.125, 4096, FACE, 0.20, 0.004)

    def figures(x, values, scale, size, squeeze):
        """Each figure as far out as its width lets it stand clear of its mark: on one circle the three-digit ones at the side ran into theirs."""
        for v in values:
            a, wide = math.radians(float(scale(v))), size * squeeze * (0.87 * len(str(v)) - 0.08)
            d.figures(x, 0, 0.0400 - 0.5 * (abs(math.sin(a)) * wide + abs(math.cos(a)) * size), (v,), scale, size, ORANGE, "digital", squeeze=squeeze)
    x, R = -APART, 0.0530
    d.ticks(x, 0, 0.0418, R, SPEED(np.arange(0, 321, 20)), 0.00130, ORANGE, 0.9)
    d.ticks(x, 0, 0.0452, R, SPEED(np.arange(10, 311, 20)), 0.00070, "#d8683a", 0.9)
    # In the car every long mark has its figure and a ring of miles lies inside them. Seen from the seat such figures are ten pixels high and the miles four: on the move they ran together and fell to
    # crumbs. So every second one, larger, and no miles.
    figures(x, range(0, 321, 40), SPEED, 0.0066, 0.86)
    d.words("km/h", x, -0.0135, 0.0032, ORANGE, "arialbd")
    x = APART
    d.arc(x, 0, 0.0512, REVS(69), REVS(100) + 0.6, 0.0036, RED)
    d.ticks(x, 0, 0.0418, R, REVS(np.arange(0, 101, 10)), 0.00130, ORANGE, 0.9)
    d.ticks(x, 0, 0.0452, R, REVS(np.arange(5, 100, 10)), 0.00070, "#d8683a", 0.9)
    figures(x, range(0, 101, 10), REVS, 0.0061, 0.9)
    d.words("x100", x, -0.0125, 0.0028, ORANGE, "arialbd").words("r/min", x, -0.0168, 0.0028, ORANGE, "arialbd")
    for y, scale, marks, between, sign, unit_ in ((0.0008 + 0.0285, OIL, (0, 5, 10), (2.5, 7.5), "oil", "bar"), (0.0008 - 0.0285, WATER, (60, 90, 120), (75, 105), "temp", "\u00b0C")):
        c = y - 0.0085                                          # the spindle
        d.ticks(0, c, 0.0205, 0.0252, scale(np.array(marks)), 0.0010, ORANGE).ticks(0, c, 0.0218, 0.0252, scale(np.array(between)), 0.0006, ORANGE)
        d.figures(0, c, 0.0155, marks, scale, 0.0036, ORANGE, "digital", squeeze=0.80)
        d.words(unit_, 0.0148, y - 0.0035 - 0.004, 0.0019, ORANGE, "arialbd").icon(sign, 0, y - 0.0162, 0.0050, "#ff9a28")
    d.done(lit=(0.9, 0.9, 0.9))
    faces = [d.face(circle(DIAL + 0.0008, 96, s * APART, 0), z=-0.0102) for s in (-1, 1)] + [d.face(circle(SMALL + 0.0008, 64, 0, 0.0008 + s * 0.0285), z=-0.0082) for s in (-1, 1)]
    # The glossy lower third of the big ones; the odometer's window and the trip knob in the left one.
    a = np.linspace(-1, 1, 25)
    chord, r = 0.0495, DIAL - 0.0004
    top = np.stack([a * chord, -0.0282 + 0.0045 * (1 - a * a)], 1)
    b = np.linspace(math.atan2(top[0, 1], top[0, 0]), math.atan2(top[-1, 1], top[-1, 0]), 40)[1:-1]
    b = np.linspace(math.atan2(-0.0282, -math.sqrt(r * r - 0.0282 ** 2)) + 2 * math.pi, math.atan2(-0.0282, math.sqrt(r * r - 0.0282 ** 2)) + 2 * math.pi, 40)
    o = np.vstack([top[::-1] * (math.sqrt(r * r - 0.0282 ** 2) / chord, 1), np.stack([r * np.cos(b), r * np.sin(b)], 1)[1:-1]])
    o = o if area2(o) > 0 else o[::-1]
    window = moved2(box2(0.0315, 0.0052, 0.0005), -0.0035, -0.0405)
    for s, holes in ((-1, [Hole(window, 0.0022, 0.0004)]), (1, [])):
        faces.append(panel(Plane(frame((s * APART, 0, -0.0066), (0, 0, 1), (0, 1, 0))), o, holes, 0.0007, 0.0030, 0.008, mat="C_Gloss").aged(0.3, 0))
    faces.append(knob(0.0030, 0.0065, 0, mark=None, edge=0.0010, mat="C_Legend").geo.move(-APART + 0.0228, -0.0400, -0.0066))
    return Geo.join(faces)


def binnacle():
    car.material("C_Tunnel", "plastic_fine", 0.030, rough=1.25, bump=0.6)
    skin, deep = hood()
    car.add("Cabin_Binnacle", skin + plates(deep) + dials().at(F), 0.016)
    hand = needle(0.0465, 0.0, 0.0036, 0.0024, 0.0011, 0.0050, 0.0022, 0.0030)
    small = needle(0.0212, 0.0, 0.0019, 0.0013, 0.0008, 0.0026, 0.0014, 0.0022)
    face = lambda x, y, z: shifted(F, x, y, z)
    car.needle("speed_kmh", face(-APART, 0, -0.0102), hand, table(SPEED, 0, 320))
    car.needle("rpm", face(APART, 0, -0.0102), hand, [[0, float(REVS(0))], [10, float(REVS(100))]])
    car.needle("oil_pressure", face(0, 0.0008 + 0.0285 - 0.0085, -0.0082), small, table(OIL, 0, 10))
    car.needle("water", face(0, 0.0008 - 0.0285 - 0.0085, -0.0082), small, table(WATER, 60, 120))
    car.live("odo", face(-APART - 0.0035, -0.0405, -0.0066 - 0.0012), 0.0300, 0.0043, "white")


# --- the column: shroud, stalks, lock ----------------------------------------------------------------------------------------------------------------------------------------
def column():
    at = -0.056                                                 # the shroud's front, along the column
    slot = lambda x, y, turn: Hole(moved2(rounded([(-0.003, -0.012), (0.003, -0.012), (0.003, -0.0035), (0.008, -0.0035), (0.008, 0.0035), (0.003, 0.0035), (0.003, 0.012), (-0.003, 0.012), (-0.003, 0.0035),
                                                       (-0.008, 0.0035), (-0.008, -0.0035), (-0.003, -0.0035)], 0.0009, True, 3), x, y, turn), 0.014, 0.0006, "C_Dark")
    o = rounded([(-0.056, -0.060), (0.056, -0.060), (0.068, -0.010), (0.062, 0.036), (-0.062, 0.036), (-0.068, -0.010)], [0.016, 0.016, 0.03, 0.014, 0.014, 0.03])
    body = plate(o, 0.175, 0.0045, [slot(-0.050, -0.006, 0), slot(-0.044, -0.034, 0), slot(0.052, 0.004, 0)], 0.012, arc=4, mat="C_Shroud").move(0, 0, at)
    # Each rod leaves through the middle of its slot, steeply, and bends flat above it: a straight one would cut the plate beside the slot.
    left = stalk([(-0.0475, -0.006, at - 0.012), (-0.0515, -0.006, at + 0.003), (-0.064, -0.007, at + 0.0105), (-0.110, -0.012, at + 0.0155), (-0.232, -0.024, at + 0.020)], 0.0026, 0.057, 0.0088, 0.88, square=0.72, mat="C_Spoke", grip="C_Mirror",
                 legend=ribbon(circle(0.0040, 40), 0.0011, True).move(0.004, 0, 0))
    lower = stalk([(-0.0415, -0.034, at - 0.012), (-0.0455, -0.034, at + 0.003), (-0.058, -0.0365, at + 0.009), (-0.100, -0.045, at + 0.011), (-0.196, -0.064, at + 0.012)], 0.0026, 0.044, 0.0080, 0.9, square=0.72, mat="C_Spoke", grip="C_Mirror")
    say = text("0 I II III", 0.0030, "arialbd").move(-0.006, -0.0034, 0) + icon("wiper", 0.0062).move(0.0125, 0.0010, 0)
    right = stalk([(0.0505, 0.003, at - 0.012), (0.0532, 0.005, at + 0.003), (0.0625, 0.013, at + 0.0105), (0.090, 0.038, at + 0.0150), (0.137, 0.083, at + 0.018)], 0.0026, 0.048, 0.0088, 0.88, square=0.72, mat="C_Spoke", grip="C_Mirror", legend=say)
    boss = lathe(bent([(0.0245, -0.080), (0.0245, -0.004), (0.0205, 0.0)], 0.003), 48, mat="C_Shroud") + lathe([(0.0205, 0.0), (0.0165, 0.0005)], 48, mat="C_Shroud")
    key = (boss + lock(0.0165, key=True).geo).at(shifted(np.eye(4), 0.080, -0.052, at - 0.004, yaw=14, nod=6))
    car.add("Cabin_Binnacle", (body + left + lower + right + key).at(W), 0.016)


# --- the mirror -----------------------------------------------------------------------------------------------------------------------------------------------------------------
def rear_mirror():
    """In the photographs it hangs 16 cm further forward and 7 cm lower, and a driver leans round it. The game's eye cannot, and there it hid the inside of every right-hand bend: so it hangs higher up the raked
    glass, where its lower edge stands on the horizon, a hand nearer to the driver and a fifth smaller."""
    at = np.array([-0.110, 0.350, 0.4600])
    M = frame(at, unit(car.eye - at) + unit((0, -1, 0.02)))
    foot = np.array([-0.105, 0.318, 0])
    foot[2] = car.shell.glass_over(foot[0], foot[1]) - 0.0005
    q = into(M, foot + (0, 0.004, -0.017))
    shape = box2(0.182, 0.057, 0.0130, 8)
    body, glass = mirror(shape, 0.026, 0.0046, 0.0016, [(0.0, 0.019, -0.011), (0.001, 0.0320, -0.009), (0.002, 0.0390, 0.003), tuple(q)], 0.0050, 0.0084, mat="C_Mirror")
    up = np.array(car.shell.ray((*foot[:2], 0.0), (0, 0, 1), "glass", True)[1])
    slope = np.array(car.shell.ray((foot[0], foot[1] + 0.03, 0.0), (0, 0, 1), "glass", True)[1]) - up
    down = unit(np.cross(unit(slope), (1, 0, 0)))
    down = down if down[2] < 0 else -down
    wedge = taper(box2(0.036, 0.030, 0.004, 4), box2(0.016, 0.014, 0.004, 4), 0.018, 0.0025, mat="C_Mirror").at(frame(foot, down, -unit(slope)))
    lever = plate(box2(0.013, 0.024, 0.005), 0.0060, 0.0018, mat="C_Mirror").at(shifted(M, 0.0, -0.0335, -0.012, nod=10))
    car.add("Cabin_Mirror", body.at(M) + wedge + lever, 0.01)
    car.glass(shifted(M, z=0.0002), glass)


# From a to b the blade lies, from the pivot over the knee to the hook the arm (places in the plan, car.wiper); then the axis the wiper turns about. The glass is curved: each axis is the one that
# keeps the blade within 14 mm of the glass over its whole sweep, 80 degrees for L and 40 for R, both up the glass and towards the middle. At one and the same share of their sweeps the two stay
# 14 mm clear of each other; further round, or out of step, their arms cross.
WIPERS = {"L": ((-0.085, 1.052), (-0.560, 0.940), (-0.015, 1.120), (-0.110, 1.036), (-0.255, 0.984), (0.0265, 0.5067, 0.8617)),
          "R": ((0.225, 1.012), (0.590, 0.806), (0.080, 1.128), (0.170, 1.028), (0.340, 0.922), (-0.0306, 0.5745, 0.8180))}


def wipers():
    """Two, as in the photographs: the driver's along the foot of the glass, the other one from the middle up to the right-hand pillar. Each is a node of its own, Wiper_L and Wiper_R, which the
    game turns as it turns the needles: its origin the spindle, its local z the axis (out of the glass), y up the glass."""
    for side, (a, b, pivot, knee, hook, axis) in WIPERS.items():
        f = frame(car.on_glass(*pivot, 0.008)[0], axis, (0, -0.86, 0.51))
        car._single(f"Wiper_{side}", f, car.wiper(a, b, pivot, knee, hook, "C_Shroud").at(np.linalg.inv(f)), True)


# --- the dashboard ------------------------------------------------------------------------------------------------------------------------------------------------------------
def smooth(t):
    t = np.clip(t, 0.0, 1.0)
    return t * t * (3 - 2 * t)


def mix(a, b, t):
    return a + (b - a) * t


def profile(x):
    """The dash's section at x: (y, z) from under it over its lower edge, the crease and the top's edge to the windscreen; the same from end to end, falling away to the doors."""
    t = float(smooth((abs(x) - 0.505) / 0.165))
    glass = car.shell.ray((x, 0.3, 0.214), (0, 1, 0), "glass", True)[1][1] - 0.005
    edge = (mix(0.826, 0.768, t), mix(0.222, 0.188, t))
    return [(0.930, mix(0.016, -0.004, t)), (mix(0.771, 0.755, t), mix(0.032, 0.004, t)), (mix(0.757, 0.742, t), mix(0.140, 0.122, t)), edge, (max(glass, edge[0] + 0.024), mix(0.2132, 0.194, t))]


def eye_vent(r):
    """The round outlets at the dash's ends: a ring, in it a turning disc with a smaller flap out of its middle."""
    ring = lathe(bent([(r, -0.004), (r, 0.0006), (r * 0.955, 0.0022), (r * 0.865, 0.0006), (r * 0.855, -0.010)], 0.0011, 4), 84)
    disc = lathe(bent([(r * 0.85, -0.012), (r * 0.835, -0.0022), (r * 0.79, -0.0012), (r * 0.765, -0.0030), (0.0, -0.0026)], 0.0007, 3), 84, mat="C_Face")
    flap = lathe(bent([(r * 0.545, -0.004), (r * 0.545, 0.0004), (r * 0.515, 0.0011), (r * 0.49, 0.0003), (0.0, 0.0008)], 0.0006, 3), 72, mat="C_Face").move(r * 0.20, -r * 0.10)
    return Fitting(ring + disc + flap, Hole(circle(r - 0.001, 84), 0.006, 0.0008))


def puck(r):
    """The small round outlet under them: a thick ring round a dished disc."""
    return Fitting(lathe(bent([(r, -0.003), (r * 0.99, 0.0045), (r * 0.86, 0.0068), (r * 0.70, 0.0060), (r * 0.655, 0.0020)], 0.0018, 5), 72)
                   + lathe(bent([(r * 0.655, 0.0004), (r * 0.62, 0.0030), (r * 0.56, 0.0030), (r * 0.40, 0.0012), (0.0, 0.0006)], 0.0010, 4), 64, mat="C_Face"), Hole(circle(r - 0.001, 72), 0.005, 0.0008))


def dash():
    half = [0.14, 0.30, 0.44, 0.505, 0.54, 0.58, 0.62, 0.655, 0.6855]
    D = loft([[(x, y, z) for y, z in profile(x)] for x in [-h for h in half[::-1]] + [0.0] + half], [0, 0.020, 0.0065, 0.017, 0], 0.008, ABOVE)
    u = lambda x: D.find((x, *profile(x)[2]))[0]
    low, fold, top = (D.find((0.30, *profile(0.30)[k]))[1] for k in (1, 2, 3))
    lid_low = D.find((0.0, 0.7595, 0.117))[1]
    lid_top, pad_top, foot = top - 0.0075, top + 0.026, low + 0.010
    made = []

    def piece(x0, x1, v0, v1, mat, seed, holes=(), seam=0.0, thread="C_Seam", r=0.0035, puff=0.0016):
        """A leather panel of the dash, padded, with a stitched row beside the crease."""
        o = rounded([(u(x0), v0), (u(x1), v0), (u(x1), v1), (u(x0), v1)], r)
        skin = D.lifted(pad(o, puff, 0.016), wave(0.0004, 0.13, seed))
        cut, things = fit(skin, list(holes))
        made.append(panel(skin, o, cut, 0.0022, 0.012, 0.010, mat=mat) + things)
        if seam:
            v = fold + math.copysign(0.0058, seam)
            made.append(stitches(skin, np.array([(u(x0) + 0.004, v), (u(x1) - 0.004, v)]), 0.0047, 0.0034, 0.0006, seed=seed, mat=thread))

    # The top: one skin from door to door; it comes down beside the lid as a narrow frame.
    a, b, c, d = u(-0.1655), u(-0.1455), u(0.1285), u(0.1365)
    ends = u(-0.6845), u(0.6845)
    o = rounded([(ends[0], pad_top), (a, pad_top), (a, foot), (b, foot), (b, lid_top), (c, lid_top), (c, foot), (d, foot), (d, pad_top), (ends[1], pad_top), (ends[1], D.V - 0.0015), (ends[0], D.V - 0.0015)],
                [0.003, 0.003, 0.004, 0.004, 0.004, 0.004, 0.0028, 0.0028, 0.006, 0.003, 0.003, 0.003])
    slots = []
    for k in range(-3, 4):
        x = -0.001 + 0.1545 * k
        y = min(0.938, profile(x)[4][0] - 0.050)
        slots.append(Hole(moved2(box2(0.098, 0.0115, 0.0056), *D.find((x, y, 0.2133))), 0.016, 0.0014, "C_Dark", "C_Tunnel"))
    made.append(panel(D.lifted(wave(0.0005, 0.15, 21)), o, slots, 0.0016, 0.012, 0.012, mat="C_Hood"))
    # The lid over the vents, the long pad before the passenger, the two ends with their outlets.
    piece(-0.1433, 0.1263, fold + 0.0003, lid_top - 0.0022, "C_Hood", 5, seam=1)
    piece(-0.1433, 0.1263, lid_low, fold - 0.0003, "C_Tan", 6, seam=-1, thread="C_TanSeam", puff=0.0008)
    piece(0.1395, 0.5125, fold + 0.0003, pad_top - 0.0022, "C_Hood", 7, seam=1)
    piece(0.1395, 0.5125, low - 0.040, fold - 0.0003, "C_Tan", 8, seam=-1, thread="C_TanSeam")
    y, z = 0.5 * (np.array(profile(0.59)[2]) + profile(0.59)[3])
    y1, z1 = 0.45 * np.array(profile(0.578)[1]) + 0.55 * np.array(profile(0.578)[2])
    piece(0.5160, 0.6845, fold + 0.0003, pad_top - 0.0022, "C_Hood", 9, [(eye_vent(0.0355), *D.find((0.592, y, z)))], 1)
    piece(0.5160, 0.6845, low - 0.040, fold - 0.0003, "C_Tan", 10, [(puck(0.0225), *D.find((0.580, y1, z1)))], -1, "C_TanSeam")
    y, z = 0.5 * (np.array(profile(0.642)[2]) + profile(0.642)[3])
    y1, z1 = 0.45 * np.array(profile(0.642)[1]) + 0.55 * np.array(profile(0.642)[2])
    piece(-0.6845, -0.590, fold + 0.0003, pad_top - 0.0022, "C_Hood", 11, [(eye_vent(0.0300), *D.find((-0.6425, y, z)))], 1)
    piece(-0.6845, -0.590, low - 0.040, fold - 0.0003, "C_Tan", 12, [(puck(0.0205), *D.find((-0.6435, y1, z1)))], -1, "C_TanSeam")
    # Darkness behind the gaps.
    back = D.lifted(Lift(lambda uv: np.full(len(uv), -0.0135)))
    for x0, x1, v0 in ((-0.6845, 0.6845, lid_low), (-0.6845, -0.150, low - 0.040), (0.133, 0.6845, low - 0.040)):
        car.add("Cabin_Floor", back.sheet(0.03, "C_Dark", u=np.linspace(u(x0), u(x1), 24), v=back.rows(1, 0.03, low=v0, high=D.V if v0 == lid_low else lid_low)), 0.04)
    car.add("Cabin_Dash", Geo.join(made), 0.022)


def air():
    """The middle vents under the lid: three fields of thin blades, knurled wheels between them, a ledge with sliders, a satin lip."""
    x0, w = -0.0085, 0.2735
    V = frame((x0, 0.784, 0.0815), (0, -1, 0.05))
    fields = [vent(0.0868, 0.0640, 7, 0.040, -13, 4, 6, 0.0012, 0.0, 0.001, 0.0155, 0.0013, False, seed=30 + k) for k in range(3)]
    cut, things = fit(Plane(V), [(f, (k - 1) * 0.0905, 0.0) for k, f in enumerate(fields)])
    made = [panel(Plane(V), rect(-w / 2, -0.034, w / 2, 0.037), cut, 0.0005, 0.004, 0.02, mat="C_Tunnel") + things]
    rim_ = _well(rect(-w / 2, -0.050, w / 2, 0.037), 0.020, "C_Tunnel", False, 0.0225)
    made.append(rim_.at(V))
    ribs = lambda a, r, z: r - 0.0004 * (r > 0.0105) * (0.5 + 0.5 * np.cos(46 * a))
    wheel_ = lathe(bent([(0.0120, 0.0), (0.0120, 0.0020), (0.0116, 0.0026), (0.0, 0.0026)], 0.0004, 2), 184, wobble=ribs)
    wheel_ = wheel_ + wheel_.mirror(2)
    for s in (-1, 1):
        made.append(wheel_.at(shifted(V, s * 0.04525, 0.004, -0.0035, yaw=90)))
        made.append(block(0.0037, 0.018, 0.004, 0.0008, 0.0004).at(shifted(V, s * 0.04525, -0.020, 0.0)))
    S = frame((x0, 0.7705, 0.0425), (0, -0.42, 0.907), (0, 0.907, 0.42))
    slots, tabs = [], []
    for k in range(3):
        x = (k - 1) * 0.0868 - 0.0005
        slots.append(Hole(moved2(box2(0.0205, 0.0052, 0.0022), x, 0.0005), 0.004, 0.0005, "C_Dark"))
        tabs.append(block(0.0125, 0.0036, 0.0030, 0.0010, 0.0006, dish=0.0004, step=0.002).move(x + (0.0012, -0.0020, 0.0005)[k], 0.0005, -0.0008))
        for s in (-1, 1):
            tabs.append(sheet2(np.array([(0, -0.0027), (0.0043, 0), (0, 0.0027)]) if s > 0 else np.array([(0, -0.0027), (0, 0.0027), (-0.0043, 0)]), mat="C_Legend", z=0.0001).move(x + s * 0.0132, 0.0005))
    made.append((panel(FLAT, rect(-w / 2, -0.0125, w / 2, 0.0125, 0.0012), slots, 0.0006, 0.004, 0.012, mat="C_Face") + Geo.join(tabs)).at(S))
    lip = box2(0.0075, 0.0062, 0.0022, 5)
    made.append(sweep(np.array([(x0 - w / 2 - 0.001, 0.7555, 0.0350), (x0, 0.7555, 0.0350), (x0 + w / 2 + 0.001, 0.7555, 0.0350)]), lip, step=0.02, mat="C_Spoke"))
    under = loft([[(x, 0.7565, 0.0330), (x, 0.7900, -0.004), (x, 0.930, -0.010)] for x in (x0 - 0.150, x0, x0 + 0.150)], [0, 0.02, 0], 0.02, (0, 0.3, -0.6))
    made.append(under.sheet(0.02, "C_Shroud"))
    car.add("Cabin_Dash", Geo.join(made), 0.03)
    # Behind the column: the board under the binnacle.
    board = loft([[(x, 0.745, 0.120), (x, 0.775, 0.060), (x, 0.800, 0.004), (x, 0.940, -0.012)] for x in (-0.620, -0.38, -0.150)], [0, 0.02, 0.02, 0], 0.02, (-0.38, 0.2, -0.3))
    car.add("Cabin_Dash", board.sheet(0.02, "C_Shroud"), 0.03)


# --- round the windows ----------------------------------------------------------------------------------------------------------------------------------------------------------
# Measured on the old body, the right-hand side: at y the windscreen's edge (x, z) and the door window's upper edge (x, z).
_Y = np.array([0.80, 0.76, 0.72, 0.68, 0.64, 0.60, 0.55, 0.50, 0.45, 0.40, 0.35, 0.30, 0.25, 0.20, 0.15, 0.10, 0.0, -0.10, -0.20, -0.30, -0.34])
_WX = np.array([0.714, 0.702, 0.690, 0.678, 0.665, 0.653, 0.637, 0.622, 0.606, 0.591, 0.575, 0.560, 0.544, 0.527, 0.505, 0.490, 0.476, 0.466, 0.460, 0.457, 0.457])
_WZ = np.array([0.200, 0.222, 0.244, 0.266, 0.289, 0.311, 0.338, 0.366, 0.394, 0.417, 0.444, 0.471, 0.499, 0.525, 0.541, 0.549, 0.556, 0.558, 0.557, 0.554, 0.552])
_SX = np.array([0.731, 0.719, 0.706, 0.694, 0.682, 0.670, 0.655, 0.640, 0.625, 0.610, 0.595, 0.580, 0.566, 0.553, 0.543, 0.534, 0.522, 0.513, 0.507, 0.504, 0.504])
_SZ = np.array([0.166, 0.188, 0.210, 0.232, 0.253, 0.275, 0.302, 0.330, 0.359, 0.387, 0.414, 0.440, 0.464, 0.485, 0.502, 0.513, 0.526, 0.531, 0.531, 0.528, 0.526])


_FIT = {}


def edge_at(y, what):
    """The windscreen's (w) or the door window's (s) edge at y, right-hand side (the measured points smoothed, so that the trims run without a kink)."""
    if what not in _FIT:
        x, z = (_WX, _WZ) if what == "w" else (_SX, _SZ)
        far = _Y > 0.23
        line = [np.polyfit(_Y[far], q[far], 3) for q in (x, z)]
        fine = np.linspace(_Y[-1], _Y[0], 150)
        got = [np.where(fine > 0.24, np.polyval(l, fine), np.interp(fine, _Y[::-1], q[::-1])) for l, q in zip(line, (x, z))]
        for _ in range(14):
            got = [np.r_[g[0], 0.25 * g[:-2] + 0.5 * g[1:-1] + 0.25 * g[2:], g[-1]] for g in got]
        _FIT[what] = fine, got
    fine, (x, z) = _FIT[what]
    return np.array([np.interp(y, fine, x), y, np.interp(y, fine, z)])


def both(geo):
    """A piece and its mirror image on the other side of the car."""
    return geo + geo.mirror(0)


def rubber_at(ys):
    """How far (m) the old car's own window rubber and frame stand into the cabin from the door window's edge at each y, along (-0.866, -0.5) in x, z: what the trim has to cover."""
    shell = car.shell
    mine = np.array([n in ("Object_66", "Object_14") for n in shell.names])[shell.node]
    tri = shell.tri[mine]
    tri = tri[(tri[..., 0].mean(1) > 0) & (tri[..., 2].mean(1) > 0.10)]
    need = []
    for y in ys:
        e = edge_at(y, "s")[[0, 2]]
        side = tri[..., 1] - y
        most = 0.0
        for i, j in ((0, 1), (1, 2), (2, 0)):
            c = (side[:, i] < 0) != (side[:, j] < 0)
            k = (side[c, i] / (side[c, i] - side[c, j]))[:, None]
            q = (tri[c, i] + (tri[c, j] - tri[c, i]) * k)[:, [0, 2]] - e
            along_, out = q @ (0.50, -0.866), q @ (-0.866, -0.50)
            hit = out[(along_ > -0.022) & (along_ < 0.024) & (out < 0.035)]
            most = max(most, float(hit.max()) if len(hit) else 0.0)
        need.append(most)
    need = np.array(need)
    need = np.maximum(need, np.maximum(np.r_[need[1:], need[-1]], np.r_[need[0], need[:-1]]))
    return np.convolve(np.r_[need[0], need, need[-1]], (0.25, 0.5, 0.25), "valid")


def pillars():
    """The trims over the windscreen pillars and the rails above the doors, one padded skin each side; the rubber seal the door's window closes against; the windscreen's black border."""
    cage, path = [], []
    need = dict(zip(_Y[:-1], rubber_at(_Y[:-1])))
    log("the old window rubber stands in by (mm): " + " ".join(f"{y:.2f}:{1000 * v:.0f}" for y, v in need.items()))
    for y in _Y[:-1]:
        w, e = edge_at(y, "w"), edge_at(y, "s")
        t = float(smooth((0.26 - y) / 0.10))                     # 0 along the windscreen, 1 along the roof
        d = unit((e - w)[[0, 2]])
        n = np.array([-abs(d[1]), -abs(d[0])]) if d[0] >= 0 else np.array([-1.0, 0.0])      # into the cabin
        n = unit(np.array([d[1], -d[0]])) if d[1] < 0 else n
        n = n if n[0] < 0 else -n
        gw = unit(np.array([-0.86, 0.50]))                       # along the windscreen, away from its edge
        gs = unit(np.array([0.50, -0.866]))                      # down the side window
        W2, S2 = w[[0, 2]], e[[0, 2]]
        c0 = mix(W2 + gw * 0.019 + n * 0.0035, W2 + np.array([-0.050, 0.006]), t)
        c1 = mix(W2 + gw * 0.013 + n * 0.0175, W2 + np.array([-0.012, -0.008]), t)
        c2 = mix(S2 - gs * 0.001 + n * 0.0215, S2 + np.array([-0.026, -0.012]), t)
        c3 = S2 + gs * 0.0165 + n * 0.0065
        m = np.array([-0.866, -0.50])
        c2, c3 = (c + m * max(0.0, need[y] + more - float((c - S2) @ m)) for c, more in ((c2, 0.0045), (c3, 0.0025)))
        path.append((c3[0] + gs[0] * 0.0020, y, c3[1] + gs[1] * 0.0020))
        cage.append([(c[0], y, c[1]) for c in (c0, c1, c2, c3)])
    skin = loft(cage, [0, 0.0085, 0.010, 0], 0.012, (0.0, 0.1, 0.35)).lifted(wave(0.0004, 0.16, 41))
    trim = skin.sheet(0.012, "C_Pillar")
    rubber = pipe(spline(np.array(path), 0.012), 0.0058, 10, mat="C_Rubber", ends="round")
    car.add("Cabin_Roof", both(trim + rubber), 0.02)
    # The black border baked into the windscreen: along the pillars and along the dash.
    side = []
    for y in np.linspace(0.79, 0.235, 48):
        row = []
        for k in (0.0, 0.013, 0.026):
            q = car.shell.nearest(edge_at(y, "w") + np.array([-0.86, 0, 0.50]) * k + (0, 0, -0.004), "glass")[1]
            row.append(q + (-0.0014, 0, -0.0026))
        side.append(row)
    side = np.array(side)
    for _ in range(6):
        side[1:-1] = 0.25 * side[:-2] + 0.5 * side[1:-1] + 0.25 * side[2:]
    side = strip(np.array(side)[:, ::-1], mat="C_Tunnel")
    side = side if side.normals()[2][:, 0].mean() < 0 else side.flip()
    low = []
    for x in np.linspace(-0.70, 0.70, 71):
        row = []
        for z in (0.2225, 0.2150, 0.2065):
            hit = car.shell.ray((x, 0.3, z), (0, 1, 0), "glass", True)
            row.append(hit[1] + (0, -0.004, 0))
        row.append(row[2] + (row[2] - row[1]) * 1.6)
        low.append(row[::-1])
    low = strip(np.array(low), mat="C_Tunnel")
    low = low if low.normals()[2][:, 1].mean() < 0 else low.flip()
    car.add("Cabin_Roof", both(side) + low, 0.03)
    # Behind the dash's ends one would see into the wheel arches.
    ways = np.array([(0.540, 0.965), (0.600, 0.930), (0.655, 0.885), (0.695, 0.835), (0.712, 0.785)])
    shut = strip(np.array([[(x, y, z) for z in np.linspace(0.05, car.shell.ray((x, y, 0.05), (0, 0, 1), "all", True)[1][2] - 0.003, 3)] for x, y in ways]), mat="C_Dark")
    shut = shut if shut.normals()[2][:, 0].mean() < 0 else shut.flip()
    car.add("Cabin_Lining", both(shut), 0.045)


def roof():
    """Lining, header with the lamp console, sun visors."""
    car.material("C_Lining", "lining_cloth", (0.50, 0.42, 0.32))
    top = lambda x, y: 0.578 - 0.075 * x * x - 0.10 * max(0.0, y - 0.0) ** 2 * 3 - 0.055 * min(0.0, y + 0.1) ** 2 * 3
    grid = [[(x, y, 0.45) for y in np.linspace(0.165, -0.605, 30)] for x in np.linspace(-0.478, 0.478, 34)]
    skin = car.shell.lining(np.array(grid), (0, 0, 1), 0.013, "body", 0.3, 4, (0, 0, 0)).lifted(wave(0.0008, 0.22, 44))
    lining = skin.sheet(0.045, "C_Lining")
    # The header: a padded bar along the windscreen's upper edge.
    cage = []
    for x in np.linspace(-0.53, 0.53, 15):
        k = (x / 0.53) ** 2
        g = np.array([0.227 - 0.014 * k, 0.561 - 0.030 * k])      # the glass's upper edge (y, z)
        back = car.shell.ray((x if abs(x) < 0.47 else math.copysign(0.47, x), 0.10, 0.45), (0, 0, 1), "body", True)[1][2] - 0.012
        cage.append([(x, g[0] + 0.024, g[1] - 0.0125), (x, g[0] + 0.015, g[1] - 0.0195), (x, g[0] - 0.040, g[1] - 0.026), (x, 0.128, back - 0.008), (x, 0.112, back + 0.004)])
    head = loft(cage, [0, 0.009, 0.014, 0.010, 0], 0.012, (0, 0.0, 0.0)).lifted(wave(0.0005, 0.2, 45))
    car.add("Cabin_Lining", lining + head.sheet(0.020, "C_Lining"), 0.045)


# --- the doors ----------------------------------------------------------------------------------------------------------------------------------------------------------------
# The arm that runs on from the dash's crease and swoops down to the armrest: (y, z) of its line on the door panel, its crease and its lower edge, with the crease's x (right-hand door).
ARM = [((0.752, 0.176), (0.741, 0.122), (0.741, 0.012), 0.6600), ((0.690, 0.134), (0.700, 0.097), (0.692, 0.006), 0.6380), ((0.618, 0.088), (0.655, 0.069), (0.645, -0.006), 0.6270),
       ((0.544, 0.038), (0.588, 0.023), (0.585, -0.048), 0.6220), ((0.500, 0.002), (0.530, -0.020), (0.520, -0.096), 0.6200), ((0.462, -0.026), (0.485, -0.044), (0.460, -0.126), 0.6195),
       ((0.400, -0.044), (0.420, -0.060), (0.400, -0.140), 0.6195), ((0.300, -0.051), (0.315, -0.067), (0.310, -0.145), 0.6195), ((0.120, -0.053), (0.120, -0.070), (0.120, -0.148), 0.6200),
       ((-0.100, -0.052), (-0.100, -0.069), (-0.100, -0.148), 0.6210), ((-0.285, -0.048), (-0.285, -0.065), (-0.285, -0.146), 0.6220)]
_BY, _BZ = np.array([-0.35, -0.3, -0.2, -0.1, 0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.68, 0.76]), np.array([0.2035, 0.200, 0.193, 0.187, 0.182, 0.178, 0.1745, 0.172, 0.171, 0.1715, 0.174, 0.177, 0.181])
cap_z = lambda y: float(np.interp(y, _BY, _BZ)) + 0.0090       # the door's top trim, just over the window's lower edge


at_ = lambda s, y: s.find((0.6200, y, -0.070))[0]                # how far along the arm a place y lies


def door():
    """One door's inside (the right-hand one, seen from the seat: u runs back, v up); the other is its mirror image."""
    into_cabin = (0.0, 0.25, 0.05)
    ys = np.linspace(0.755, -0.285, 22)
    out = []
    # The cap under the window, with the demister slot and the lock's pin.
    cap = loft([[(0.6860, y, cap_z(y) - 0.021), (0.6755, y, cap_z(y) - 0.018), (0.6745, y, cap_z(y) - 0.0005), (0.7205, y, cap_z(y) + 0.0008)] for y in ys], [0, 0.0022, 0.0050, 0], 0.012, (0.3, 0.2, 0.5)).lifted(wave(0.0003, 0.2, 51))
    whole = rect(0.001, 0.0005, cap.U - 0.001, cap.V - 0.0005)
    a, b = cap.find((0.6990, 0.566, cap_z(0.566))), cap.find((0.6990, 0.441, cap_z(0.441)))
    slot = moved2(box2(b[0] - a[0], 0.0075, 0.0030), 0.5 * (a[0] + b[0]), a[1])
    out.append(panel(cap, whole, [Hole(slot, 0.010, 0.0012, "C_Dark", "C_Tunnel")], 0.0004, 0.002, 0.016, mat="C_Hood"))
    out.append(panel(cap.lifted(Lift(lambda uv: np.full(len(uv), 0.0011))), offset(slot, 0.0028), [Hole(offset(slot, 0.0002), 0.003, 0.0006)], 0.0007, 0.002, 0.012, mat="C_Tunnel"))
    pin = lathe(bent([(0.0072, 0.0), (0.0068, 0.0016), (0.0040, 0.0020), (0.0034, 0.0130), (0.0052, 0.0145), (0.0052, 0.0195), (0.0, 0.0212)], 0.0009, 3), 28, mat="C_Tunnel")
    out.append(pin.at(cap.frame(*cap.find((0.6990, 0.372, cap_z(0.372))))))
    out.append(pipe(np.array([(0.7185, y, cap_z(y) + 0.0022) for y in ys]), 0.0036, 8, mat="C_Rubber"))
    # The padded roll under it, behind the slanting line; the flat panel behind everything.
    roll = loft([[(0.6830, y, 0.040), (0.6610, y, 0.105), (0.6650, y, cap_z(y) - 0.0215), (0.6820, y, cap_z(y) - 0.0200)] for y in ys], [0, 0.05, 0.0110, 0], 0.012, into_cabin)
    at = lambda y, z, x=0.661: roll.find((x, y, z))
    o = np.array([at(0.405, 0.052, 0.678), at(0.10, 0.050, 0.678), (roll.U - 0.0015, at(0.0, 0.050, 0.678)[1]), (roll.U - 0.0015, roll.V - 0.004), (at(0.632, 0.150)[0], roll.V - 0.004), at(0.575, 0.118), at(0.522, 0.082), at(0.473, 0.062, 0.674)])
    o = rounded(o, [0.04, 0.05, 0.010, 0.006, 0.012, 0.05, 0.05, 0.05])
    soft = roll.lifted(wave(0.0009, 0.20, 52), pad(o, 0.0020, 0.020))
    out.append(panel(soft, o, (), 0.0050, 0.012, 0.013, mat="C_Tan"))
    flat = Surface(np.array([[(0.6860, y, z) for z in np.linspace(-0.075, 0.176, 9)] for y in np.linspace(0.757, -0.285, 24)])).lifted(wave(0.0007, 0.25, 53))
    out.append(flat.sheet(0.022, "C_Tan"))
    # The arm.
    out_at = lambda y: 0.6325 + 0.0175 * float(smooth((y - 0.62) / 0.12))
    arm = loft([[(out_at(l[0]) + 0.0005, l[0], l[1] - 0.030), (x + 0.001, *l), (x, *c), (0.6855, *p)] for p, c, l, x in ARM], [0, 0.024, 0.0095, 0], 0.012, into_cabin)
    crease = arm.find((ARM[6][3], *ARM[6][1]))[1]
    line = np.array([(0.004, crease), (arm.U - 0.003, crease)])
    skin = arm.lifted(groove(line, 0.0011, 0.0018), wave(0.0007, 0.16, 54))
    spot = lambda x, y, z: skin.find((x, y, z))
    tray = np.array([spot(0.6330, 0.487, -0.040), spot(0.6750, 0.462, -0.022), spot(0.6750, 0.612, 0.083), spot(0.6330, 0.645, 0.062)])
    tray = rounded(tray if area2(tray) > 0 else tray[::-1], 0.0060)
    pocket = np.array([spot(0.6350, 0.045, -0.065), spot(0.6770, 0.035, -0.055), spot(0.6770, 0.285, -0.053), spot(0.6350, 0.300, -0.062)])
    pocket = rounded(pocket if area2(pocket) > 0 else pocket[::-1], 0.0070)
    out.append(panel(skin, rect(0.0015, 0.0005, arm.U - 0.0015, arm.V - 0.001), [Hole(offset(tray, 0.002), 0.006, 0.0014), Hole(pocket, 0.0085, 0.0022, "C_Dark")], 0.0010, 0.004, 0.012, mat="C_Tan"))
    seen = np.array([line[0], (at_(arm, 0.02), crease)])         # behind the seat nobody sees them
    out.append(stitches(skin, seen, 0.0050, 0.0036, 0.0006, 0.0095, seed=55, mat="C_TanSeam"))
    # The switch tray let into the arm: a black frame round a deep and a shallow well.
    mid = tray.mean(0)
    n = unit(np.array(spot(0.6540, 0.474, -0.031)) - spot(0.6540, 0.628, 0.073))
    cut = lambda k: mid + n * k
    shallow, deep = offset(clip2(tray, cut(0.020), cut(1.0)), -0.0030), offset(clip2(tray, cut(0.014), cut(-1.0)), -0.0030)
    raised = skin.lifted(Lift(lambda uv: np.full(len(uv), 0.0012)))
    out.append(panel(raised, offset(tray, 0.0036), [Hole(deep, 0.026, 0.0009, "C_Dark"), Hole(shallow, 0.0075, 0.0009, "C_Face")], 0.0010, 0.004, 0.010, mat="C_Tunnel"))
    lever = skin.frame(*(mid + n * 0.058), out=-0.0062)
    turn = math.degrees(math.atan2(n[1], n[0]))
    out.append(block(0.046, 0.017, 0.0065, 0.0030, 0.0014, dish=0.0022, step=0.003, mat="C_Spoke").at(shifted(lever, spin=-turn)))
    # The pull.
    way = spline(np.array([(0.6855, 0.532, 0.084), (0.6700, 0.512, 0.0800), (0.6520, 0.470, 0.0660), (0.6430, 0.416, 0.0340), (0.6420, 0.374, -0.0080), (0.6460, 0.350, -0.0400), (0.6540, 0.338, -0.0720)]), 0.007)
    k = np.interp(np.linspace(0, 1, len(way)), [0, 0.10, 0.25, 0.8, 1], [0.55, 0.80, 1.0, 1.0, 1.10])
    out.append(sweep(way, box2(0.0290, 0.0200, 0.0092, 6), up=(-1, 0, 0), scale=k, ends="round", round_end=0.006, mat="C_Tan"))
    # Below the arm: the flat lower panel, the door's rubber, the sill's carpet.
    under = np.array([l for _, _, l, _ in ARM])[::-1]
    low = Surface(np.array([[(out_at(y), y, z) for z in np.linspace(-0.268, np.interp(y, under[:, 0], under[:, 1]) - 0.004, 9)] for y in np.linspace(0.748, -0.285, 30)])).lifted(wave(0.0008, 0.22, 56))
    out.append(low.sheet(0.025, "C_Tan"))
    shut = np.array([(0.6400, 0.7480, 0.000), (0.6330, 0.7480, -0.10), (0.6310, 0.7480, -0.235), (0.6300, 0.7280, -0.2660), (0.6300, 0.690, -0.2690), (0.6300, -0.285, -0.2690)])
    out.append(pipe(rounded(shut, 0.03, False, 8), 0.0062, 10, mat="C_Rubber"))
    # The black corner behind the outside mirror.
    A, B, C = np.array([0.7175, 0.5680, 0.1835]), edge_at(0.566, "s") + (-0.0075, 0, -0.0045), np.array([0.7110, 0.7520, 0.1945])
    out_ = unit(np.cross(B - A, C - A))
    f = frame(A, out_ if out_[0] < 0 else -out_, (0, 0, 1))
    tri = into(f, np.array([A, B, C]))[:, :2]
    tri = rounded(tri if area2(tri) > 0 else tri[::-1], 0.0050)
    out.append(panel(Plane(f), tri, (), 0.0022, 0.0080, 0.02, mat="C_Shroud"))
    return Geo.join(out)


def doors():
    right = door()
    car.add("Cabin_Door_R", right, 0.030)
    car.add("Cabin_Door_L", right.mirror(0), 0.030)
    # What one sees from outside between the strakes: darkness, not the cabin.
    veil = strip(np.array([[(0.7060, y, z) for z in (-0.37, -0.1, 0.10)] for y in np.linspace(-0.285, 0.70, 5)]), mat="C_Dark")
    veil = veil if veil.normals()[2][:, 0].mean() > 0 else veil.flip()
    car.add("Body_Veil", both(veil), 0.2)
    # Behind the doors' gaps: black, where the body's red would show.
    front = strip(np.array([[(x, 0.7715, z) for z in (-0.300, -0.15, 0.0, 0.158)] for x in (0.612, 0.660, 0.703)]), mat="C_Rubber")
    front = front if front.normals()[2][:, 1].mean() < 0 else front.flip()
    foot = strip(np.array([[(x, y, -0.2765) for y in (-0.62, -0.15, 0.30, 0.7705)] for x in (0.628, 0.665, 0.703)]), mat="C_Rubber")
    foot = foot if foot.normals()[2][:, 2].mean() > 0 else foot.flip()
    car.add("Cabin_Floor", both(front + foot), 0.04)


# --- the console --------------------------------------------------------------------------------------------------------------------------------------------------------------
TOP = frame((0.0, 0.455, -0.2125), (0, -0.055, 0.9985), (0, 1, 0.055))        # its top: x right, y forward, z up
LADDER = frame((0.0, 0.652, -0.2240), (0, -0.811, 0.585), (0, 0.585, 0.811))  # the frame that leans up to the dash: y up along it


def gate():
    """The open gate: a polished plate with three lanes, the bent lever, the black ball with the pattern."""
    f = shifted(TOP, -0.1050, 0.0545, -0.0170)
    w, l, a = 0.0050, 0.0315, 0.0165
    lanes = np.array([(-a - w, -l), (-a + w, -l), (-a + w, -w), (-w, -w), (-w, -l), (w, -l), (w, -w), (a - w, -w), (a - w, -l), (a + w, -l), (a + w, l), (a - w, l), (a - w, w), (w, w), (w, l), (-w, l), (-w, w), (-a + w, w), (-a + w, l), (-a - w, l)])
    made = [panel(FLAT, box2(0.0570, 0.0920, 0.0075), [Hole(rounded(lanes, 0.0030, True, 4), 0.0045, 0.0005)], 0.0007, 0.0032, 0.010, mat="C_Steel"), _well(box2(0.0540, 0.0890, 0.006), 0.030, "C_Dark", True, -0.0044)]
    for x, y in ((-0.0235, 0.0400), (0.0235, 0.0400), (-0.0235, -0.0400), (0.0235, -0.0400)):
        made.append(screw(0.0031, 0.0011, "hex", 10 + 900 * x).geo.move(x, y, 0.0))
    rod_ = spline(np.array([(0, 0.0005, -0.022), (0, 0.0005, 0.018), (0.001, -0.002, 0.040), (0.004, -0.010, 0.066), (0.0125, -0.0315, 0.1400)]), 0.004)
    made.append(pipe(rod_, np.interp(rod_[:, 2], [-0.02, 0.03, 0.14], [0.0060, 0.0056, 0.0046]), 20, mat="C_Chrome", ends="open"))
    c, up = rod_[-1] + unit(rod_[-1] - rod_[-6]) * 0.0205, unit(rod_[-1] - rod_[-6])
    ball_ = lathe(np.vstack([[(0.0064, -0.0232)], np.stack([0.0243 * np.sin(t), -0.0243 * np.cos(t)], 1)[:-1], [(0, 0.0243)]]) if (t := np.linspace(0.30, math.pi, 26)) is not None else None, 56, mat="C_Gloss")
    collar = lathe(bent([(0.0072, -0.0290), (0.0072, -0.0225), (0.0060, -0.0218)], 0.0006, 3), 28, mat="C_Chrome")
    marks = [ribbon(np.array(q), 0.0009) for q in ([(-0.0065, 0.0052), (-0.0065, -0.0052)], [(0, 0.0052), (0, -0.0052)], [(0.0065, 0.0052), (0.0065, -0.0052)], [(-0.0065, 0), (0.0065, 0)])]
    marks += [text(q, 0.0031).move(x, y, 0) for q, x, y in (("R", -0.0065, 0.0086), ("1", -0.0065, -0.0086), ("2", 0, 0.0086), ("3", 0, -0.0086), ("4", 0.0065, 0.0086), ("5", 0.0065, -0.0086))]
    pattern = Geo.join(marks).split(0.0025).map(lambda P: np.c_[P[:, :2], np.sqrt(np.maximum(0.02437 ** 2 - (P[:, :2] ** 2).sum(1), 0))])
    head = frame(c, up, (0, 1, 0))
    made += [(ball_ + collar + pattern).at(head)]
    return Geo.join(made).at(f)


def keys():
    """The switch field: rows of black squares with turning knobs in coloured rings, round buttons, rockers, two sliders."""
    ring = lambda r0, r1, a0, a1, tint: Geo.join([sheet2(np.vstack([circle(r1, 40, start=a0, end=a1), circle(r0, 40, start=a1, end=a0)]), z=0.0017).tint(*tint)])
    YELLOW, RED_, BLUE, GREEN = (1.0, 0.62, 0.02), (0.85, 0.05, 0.03), (0.05, 0.22, 0.85), (0.10, 0.65, 0.20)
    rows_ = [-0.003, -0.047, -0.091, -0.1355]
    made, cells = [], []
    def cell(x, y, w=0.0385, h=0.0430):
        cells.append(block(w - 0.0010, h - 0.0010, 0.0016, 0.0014, 0.0005, mat="C_Face").at(jitter(frame((x, y, 0), (0, 0, 1), (0, 1, 0)), len(cells), 0.15, 0.2)))
    c0, c1, c2 = -0.0405, -0.0010, 0.0345
    on = lambda g, x, y, z=0.0016: g.move(x, y, z)
    for r in rows_:
        cell(c0, r); cell(c1, r); cell(c2, r, 0.0310)
    big = lambda turn, **k: knob(0.0165, 0.0165, 40, 0.0005, 0.0012, 0.93, "line", mat="C_Shroud", turn=turn, **k).geo
    made += [ring(0.0172, 0.0212, 170, 420, YELLOW).move(c1, rows_[0], 0), on(big(-40), c1, rows_[0]), icon("fan", 0.0052).move(c1 - 0.0148, rows_[0] - 0.0165, 0.0017)]
    made += [ring(0.0172, 0.0212, 100, 265, RED_).move(c1, rows_[1], 0), ring(0.0172, 0.0212, 275, 440, BLUE).move(c1, rows_[1], 0), on(big(25), c1, rows_[1])]
    made += [ring(0.0172, 0.0212, 130, 410, RED_).move(c1, rows_[2], 0), on(knob(0.0135, 0.0190, 36, 0.0005, 0.0012, 0.9, "dot", 0.0030, mat="C_Shroud", cap="C_Chrome", turn=60).geo, c1, rows_[2])]
    made += [on(knob(0.0105, 0.0135, 0, 0, 0.0022, 0.86, "dot", mat="C_Shroud", turn=-30).geo, c0, rows_[0]), text("L  R", 0.0026).move(c0, rows_[0] + 0.0158, 0.0017)]
    for y, sign, tint in ((rows_[1], "hazard", RED_), (rows_[2], "park", GREEN)):
        made.append(on(lathe(bent([(0.0128, -0.001), (0.0128, 0.0010), (0.0116, 0.0012), (0.0112, 0.0028), (0.0, 0.0034)], 0.0006, 3), 48, mat="C_Gloss"), c0, y))
        made.append(on(icon(sign, 0.0095).tint(*tint) if sign == "park" else icon(sign, 0.0100), c0, y, 0.0051))
    made += [on(rocker(0.0270, 0.0150, 8, 0.0042, mat="C_Shroud", legend=icon("lamp", 0.0050)).geo, c0, rows_[3], 0.0010)]
    for k, sign in enumerate(("up", "up", "down", "fuel")):
        made.append(on(rocker(0.0265, 0.0150, 8 if k % 2 else -8, 0.0044, mat="C_Shroud", legend=icon(sign, 0.0048)).geo, c2, rows_[k], 0.0010))
    for sx in (-1, 1):
        made.append(sheet2(rect(-0.0140, -0.0028, 0.0140, 0.0028, 0.0010), mat="C_Dark", z=0.0017).move(c1, rows_[3] + sx * 0.0080, 0))
        made.append(block(0.0062, 0.0078, 0.0040, 0.0010, 0.0007, mat="C_Shroud").move(c1 + sx * 0.004, rows_[3] + sx * 0.0080, 0.0016))
    for sx in (-0.0145, 0, 0.0145):
        made.append(icon("recirc" if sx else "fan", 0.0040).move(c1 + sx, rows_[3] + 0.0175, 0.0017))
    # The four small switches before them.
    for k, y in enumerate((0.125, 0.087, 0.0675, 0.0475)):
        made.append(block(0.0150, 0.0150, 0.0014, 0.0010, 0.0004, mat="C_Face").move(0.0045, y, 0))
        made.append(lathe(bent([(0.0060, 0.0), (0.0058, 0.0075), (0.0, 0.0078)], 0.0008, 3), 32, mat="C_Shroud").move(0.0045, y, 0.0014))
        made.append(icon(("wiper", "fog", "rear", "beam")[k], 0.0048).move(0.0045, y, 0.0093))
    return Geo.join(made + cells)


def console():
    car.material("C_Plate", "plastic_fine", 0.036, rough=1.0, bump=0.7)
    parts = []
    # The plate that carries the switches, with a grille of ribs where the radio's frame stands on it.
    o = rounded([(-0.0625, -0.166), (0.0670, -0.166), (0.0670, 0.196), (-0.0625, 0.196)], 0.004)
    well = Hole(rect(-0.0520, 0.1530, 0.0545, 0.1935, 0.002), 0.010, 0.0008, "C_Dark")
    tray = [Hole(moved2(box2(0.0085, 0.0730, 0.0035), 0.0575, y), 0.012, 0.0009, "C_Dark") for y in (-0.119, -0.038)]
    base = panel(Plane(TOP, [wave(0.0003, 0.1, 61)]), o, [well] + tray, 0.0025, 0.020, 0.014, mat="C_Plate")
    ribs = Geo.join([block(0.1062, 0.0014, 0.0075, 0.0005, 0.0004, mat="C_Plate").move(0.00125, 0.1548 + 0.00285 * k, -0.0085) for k in range(14)])
    rail = panel(FLAT, rect(-0.0045, -0.186, 0.0045, 0.020, 0.0035), (), 0.0030, 0.016, 0.02, mat="C_Plate").move(-0.0645, 0.020, 0.0110)
    parts += [base, (ribs + rail + keys()).at(TOP), gate()]
    # The leaning frame: two satin rails, cross bars, dark trays between them, the clock and the trip panel.
    face = Picture(car, "console", 0.110, 0.160, 2048, "#0c0c0d", 0.22)
    face.disc(-0.022, 0.050, 0.0245, "#0b0b0c", rim="#2a2a2c")
    clock = swing(0, 12, 0, 360)
    face.ticks(-0.022, 0.050, 0.0195, 0.0230, clock(np.arange(12)), 0.0009, ORANGE).figures(-0.022, 0.050, 0.0152, (3, 6, 9, 12), clock, 0.0036, ORANGE, "digital")
    face.line([(-0.022, 0.050), (-0.022 + 0.0100 * math.sin(math.radians(clock(10.2))), 0.050 + 0.0100 * math.cos(math.radians(clock(10.2))))], 0.0013, "#e8e2d2").line([(-0.022, 0.050), (-0.022 + 0.0165 * math.sin(math.radians(66)), 0.050 + 0.0165 * math.cos(math.radians(66)))], 0.0010, "#e8e2d2").disc(-0.022, 0.050, 0.0022, "#1a1a1a")
    face.shape(rect(-0.050, -0.074, 0.050, 0.012, 0.003), "#101011")
    for y, digits in ((-0.008, "10:12"), (-0.030, "21.5")):
        face.shape(rect(-0.042, y - 0.0065, -0.006, y + 0.0065, 0.0012), "#160605", rough=0.12).words(digits, -0.024, y, 0.0072, "#ff4a26", "digital")
    face.words("CLOCK", 0.008, -0.008, 0.0022, PALE).words("TEMP", 0.007, -0.030, 0.0022, PALE)
    for k in range(4):
        face.shape(moved2(box2(0.0170, 0.0080, 0.0012), -0.0345 + 0.0230 * k, -0.0560), "#1d1d1f", rough=0.5).words(("H", "M", "SET", "AC")[k], -0.0345 + 0.0230 * k, -0.0560, 0.0024, PALE)
    face.done(lit=(0.5, 0.5, 0.5))
    side = box2(0.0140, 0.0110, 0.0028, 4)
    for s_ in (-1, 1):
        parts.append(sweep(np.array([(s_ * 0.0585, -0.006, 0.002), (s_ * 0.0585, 0.13, 0.002), (s_ * 0.0585, 0.285, 0.002)]), side, up=(0, 0, 1), step=0.02, mat="C_Spoke").at(LADDER))
    for y in (0.004, 0.104, 0.184):
        parts.append(sweep(np.array([(-0.0515, y, 0.0005), (0, y, 0.0005), (0.0515, y, 0.0005)]), box2(0.0075, 0.0080, 0.0024, 4), up=(0, 0, 1), step=0.03, mat="C_Spoke").at(LADDER))
    parts.append(_well(rect(-0.0515, 0.104, 0.0515, 0.285), 0.060, "C_Tunnel", True, 0.004).at(LADDER))
    parts.append((sheet2(rect(-0.0515, 0.004, 0.0515, 0.104), mat="C_Tunnel", z=-0.0100) + face.face(rect(-0.0500, -0.0760, 0.0500, 0.0140, 0.002)).move(0, 0.0855, -0.0060)).at(LADDER))
    parts.append(tube(0.0262, 0.004, ring="C_Gloss", ring_w=0.0030, proud=0.0030).at(shifted(LADDER, -0.0220, 0.144, -0.0140)) + face.face(circle(0.0258, 64, -0.022, 0.050)).move(0, 0.094, -0.0170).at(LADDER))
    for x, y in ((0.034, 0.078), (0.034, 0.050)):
        parts.append((knob(0.0062, 0.0125, 20, 0.0003, 0.0009, 0.95, None, mat="C_Shroud", cap="C_Chrome").geo.move(x, y, -0.0058)).at(LADDER))
    # The tan sides from the floor to the dash; the bulge that carries the gate.
    outline = np.array([(-0.42, -0.378), (0.94, -0.378), (0.94, 0.030), (0.835, 0.012), (0.660, -0.2290), (0.655, -0.2310), (0.290, -0.2320), (-0.42, -0.2320)])
    for s_ in (-1, 1):
        grid = np.array([[(s_ * (0.0665 + 0.020 * smooth((-0.232 - z) / 0.15)), y, z) for z in np.linspace(-0.40, 0.04, 23)] for y in np.linspace(0.96, -0.44, 30)[::-s_]])
        skin = Surface(grid).lifted(wave(0.0008, 0.2, 63 + s_))
        q = np.array([skin.find((s_ * 0.0665, y, z)) for y, z in outline])
        parts.append(panel(skin, q if area2(q) > 0 else q[::-1], (), 0.0015, 0.004, 0.022, mat="C_Tan"))
    plan = rounded([(-0.0600, 0.424), (-0.0600, 0.668), (-0.1385, 0.634), (-0.1385, 0.452)][::-1], [0.004, 0.030, 0.030, 0.004])
    bulge = slab(plan, -0.40, -0.2325, 0.0075).cut(slab(moved2(box2(0.0535, 0.0885, 0.006), -0.1050, 0.5095), -0.30, -0.20), 0.0005).mesh(0.0042, "C_Tan", turn=90)
    parts.append(bulge)
    car.add("Cabin_Console", Geo.join(parts), 0.024)
    # The armrest: a padded lid with a sewn edge.
    f = frame((-0.0040, 0.0350, -0.1760), (0, -0.02, 1), (0, 1, 0.02))
    o = box2(0.1420, 0.4960, 0.0140)
    lid = Plane(f, [pad(o, 0.0045, 0.045), groove(offset(o, -0.0125), 0.0010, 0.0016, True), wave(0.0006, 0.12, 64)])
    seam = offset(o, -0.0165)
    car.add("Cabin_Console", panel(lid, o, (), 0.0085, 0.050, 0.013, mat="C_Tan") + stitches(lid, np.vstack([seam, seam[:1]]), 0.0056, 0.0040, 0.0006, seed=65, mat="C_TanSeam"), 0.024)


# --- the seats ----------------------------------------------------------------------------------------------------------------------------------------------------------------
def seat():
    """One seat in its own frame: x across, y forward, z up, its middle at x = 0; the same height and place as the car's."""
    car.material("C_Seat", "leather_seat", (0.40, 0.205, 0.095), rough=1.0)
    ripple = lambda f, a, seed: Field(lambda P: f(P) + a * np.sin(P[:, 1] * 95 + 2.2 * np.sin(P[:, 0] * 31 + seed)) * np.sin(P[:, 0] * 17 + seed) * np.exp(-((P[:, 2] + 0.225) / 0.06) ** 2), f.low, f.high)
    # The cushion: a roll under the thighs, two flat leathers with a seam between them, a long bolster each side.
    roll = bar(0.300, 0.115, 0.105, 0.040, (0, 0.392, -0.243)).at(shifted(np.eye(4), nod=0))
    flat_ = [ripple(bar(0.147, 0.335, 0.095, 0.024, (s_ * 0.0745, 0.170, -0.272)), 0.0016, 3.0 + s_) for s_ in (-1, 1)]
    bolster = [along(np.array([(s_ * 0.186, 0.405, -0.232), (s_ * 0.189, 0.33, -0.221), (s_ * 0.189, 0.20, -0.223), (s_ * 0.186, 0.06, -0.236), (s_ * 0.180, -0.03, -0.262)]), np.array([0.040, 0.049, 0.050, 0.047, 0.040])) for s_ in (-1, 1)]
    skirt = [bar(0.092, 0.440, 0.120, 0.030, (s_ * 0.186, 0.200, -0.290)) for s_ in (-1, 1)]
    under_ = bar(0.300, 0.400, 0.083, 0.020, (0, 0.200, -0.275))            # closes the holes where the seams cross
    body = roll.melt((flat_[0].melt(flat_[1], 0.0025)) | under_, 0.0035)
    for b_, k in zip(bolster, skirt):
        body = body.melt(b_.melt(k, 0.012), 0.0035)
    cushion = body.mesh(0.0098, "C_Seat")
    # The back: leaning, in its own frame (x across, y up along it, z towards the driver).
    B = frame((0, 0.012, -0.243), (0, 0.914, 0.405), (0, -0.405, 0.914))
    low_, high_ = bar(0.292, 0.195, 0.085, 0.026, (0, 0.110, -0.012)), bar(0.292, 0.225, 0.085, 0.026, (0, 0.320, -0.012))
    wing = [along(np.array([(s_ * 0.186, 0.005, -0.004), (s_ * 0.192, 0.09, 0.022), (s_ * 0.192, 0.22, 0.030), (s_ * 0.184, 0.35, 0.016), (s_ * 0.162, 0.440, -0.012)]), np.array([0.040, 0.046, 0.048, 0.044, 0.036])) for s_ in (-1, 1)]
    shell_ = slab(rounded([(-0.218, -0.02), (0.218, -0.02), (0.222, 0.26), (0.190, 0.455), (0.105, 0.485), (-0.105, 0.485), (-0.190, 0.455), (-0.222, 0.26)], [0.03, 0.03, 0.10, 0.06, 0.05, 0.05, 0.06, 0.10]), -0.085, 0.004, 0.026)
    top_ = bar(0.300, 0.075, 0.080, 0.034, (0, 0.452, -0.022))
    back = shell_.melt(low_.melt(high_, 0.0025), 0.0035).melt(wing[0], 0.0035).melt(wing[1], 0.0035).melt(top_, 0.0035).mesh(0.0102, "C_Seat").at(B)
    head = bar(0.236, 0.268, 0.082, 0.026).mesh(0.0110, "C_Seat").at(frame((0, -0.2215, 0.2440), (0, 0.985, 0.172), (0, -0.172, 0.985)))
    # Seams: along the bolsters where the leathers meet.
    out = [cushion, back, head]
    f = body
    for s_ in (-1, 1):
        for x, z in ((0.2130, -0.18),):
            p = np.array([(s_ * x, y, z) for y in np.linspace(0.385, 0.130, 60)])
            P, N = f.land(p)
            out.append(thread_along(P, N, 0.0060, 0.0044, 0.0007, seed=70 + s_, mat="C_TanSeam"))
    base = bar(0.330, 0.400, 0.090, 0.010, (0, 0.170, -0.342)).mesh(0.026, "C_Dark")
    rails = Geo.join([block(0.022, 0.520, 0.022, 0.003, 0.002, step=0.03, mat="C_Spoke").move(s_ * 0.150, 0.170, -0.3715) for s_ in (-1, 1)])
    bar_ = pipe(np.array([(-0.10, 0.445, -0.300), (0.0, 0.452, -0.302), (0.10, 0.445, -0.300)]), 0.0055, 12, mat="C_Chrome", ends="round")
    return Geo.join(out + [base, rails, bar_])


def seats():
    one_ = seat()
    car.add("Cabin_Seats", one_.move(-0.368, 0.0, 0.0) + one_.move(0.345, -0.010, 0.0), 0.030)
    # The belts' buckles beside the console, red buttons up.
    b_ = block(0.026, 0.017, 0.072, 0.004, 0.0030, mat="C_Shroud") + block(0.020, 0.011, 0.0035, 0.002, 0.0010, mat="C_Legend").tint(0.75, 0.045, 0.02).move(0, 0, 0.0715) + pipe(np.array([(0, 0, 0.002), (0, 0, -0.06), (0, 0.01, -0.12)]), 0.006, 10, mat="C_Dark")
    car.add("Cabin_Console", b_.at(frame((-0.112, 0.090, -0.215), (0.08, 0.10, 1), (0, 1, 0))) + b_.at(frame((0.108, 0.085, -0.215), (-0.08, 0.12, 1), (0, 1, 0))), 0.03)


# --- the floor, the footwells, the back of the cabin --------------------------------------------------------------------------------------------------------------------------
def floor():
    car.material("C_Carpet", "carpet", (0.185, 0.105, 0.055), rough=1.0)
    car.material("C_Mat", "rubber", 0.040)
    out = []
    # Carpet from behind the seats over the floor and up the toe board, as one skin.
    way = [(-0.600, 0.020), (-0.598, -0.110), (-0.470, -0.118), (-0.405, -0.150), (-0.385, -0.372), (0.0, -0.374), (0.40, -0.376), (0.79, -0.374), (0.985, -0.175), (1.010, 0.030)]
    cage = [[(x, y, z) for y, z in way[::-1]] for x in np.linspace(-0.64, 0.64, 9)]
    skin = loft(cage, [0, 0.03, 0.05, 0, 0, 0, 0.03, 0.03, 0.03, 0][::-1], 0.03, (0, 0.2, 0.6)).lifted(wave(0.0018, 0.16, 81))
    out.append(skin.sheet(0.026, "C_Carpet"))
    # The sides of the footwells, turned in towards the pedals, with the loudspeakers.
    for s_ in (-1, 1):
        a_, b_ = np.array([s_ * 0.640, 0.7745]), np.array([s_ * 0.470, 1.015])
        line_ = [a_, b_] if s_ < 0 else [b_, a_]
        side = Surface(np.array([[(*(line_[0] + (line_[1] - line_[0]) * t), z) for z in np.linspace(-0.385, 0.045, 12)] for t in np.linspace(0, 1, 10)]))
        side = side if (side.normal([[side.U / 2, side.V / 2]])[0] @ (-s_, -0.5, 0)) > 0 else side
        c = side.find((*(a_ + (b_ - a_) * 0.50), -0.150))
        o = circle(0.0760, 72)
        rings = [(0.0, 1)] + [(0.0100 * k, 6 * k) for k in range(1, 7)]
        holes = [Hole(moved2(h.outline, *c), h.depth, h.edge, h.floor, arc=1) for h in grille(circle(0.0660, 60), 0.0017, rings=rings, depth=0.003)]
        out.append(side.lifted(wave(0.0012, 0.15, 82 + s_)).sheet(0.04, "C_Carpet"))
        out.append(side.lifted(Lift(lambda uv: np.full(len(uv), -0.004))).sheet(0.06, "C_Dark").flip())         # their other side: past the front wheel one saw the toe board's carpet through them
        out.append(panel(side.lifted(Lift(lambda uv: np.full(len(uv), 0.0042))), moved2(o, *c), holes, 0.0020, 0.0050, 0.012, mat="C_Plate"))
    # Sills: carpet over the step between the door's rubber and the floor.
    sill = loft([[(0.592, y, -0.385), (0.596, y, -0.276), (0.640, y, -0.272)] for y in (0.752, 0.3, -0.3, -0.62)], [0, 0.012, 0], 0.03, (0, 0.2, 0.3)).lifted(wave(0.0014, 0.14, 84))
    out.append(both(sill.sheet(0.024, "C_Carpet")))
    # Mats with a bound edge; the driver's has a ribbed heel pad.
    for x0, x1, seed in ((-0.560, -0.165, 85), (0.120, 0.560, 86)):
        o = rounded([(x0, 0.415), (x1, 0.415), (x1 - 0.010, 0.775), (x0 + 0.030, 0.775)], 0.035, True, 8)
        f = frame((0, 0, -0.3660), (0, 0, 1), (0, 1, 0))
        m = Plane(f, [wave(0.0016, 0.13, seed)])
        out.append(panel(m, o, (), 0.0026, 0.008, 0.022, mat="C_Carpet").tint(0.86))
        ring_ = np.vstack([offset(o, -0.0030), offset(o, -0.0030)[:1]])
        ring_ = ring_[np.r_[True, np.linalg.norm(np.diff(ring_, axis=0), axis=1) > 1e-6]]
        out.append(sweep(m.at(evenly(ring_, 0.011), 0.0006), box2(0.0075, 0.0030, 0.0013, 2), up=(0, 0, 1), closed=False, ends="open", mat="C_Tan"))
        if x0 < 0:
            pad_ = Plane(f, [Lift(lambda uv: 0.0046 + 0.0017 * np.cos(uv[:, 1] * 2 * math.pi / 0.0150))])
            out.append(panel(pad_, rect(-0.445, 0.545, -0.225, 0.745, 0.012), (), 0.0020, 0.006, 0.012, mat="C_Mat", points=np.stack(np.meshgrid(np.linspace(-0.44, -0.23, 9), np.arange(0.549, 0.742, 0.00375)), -1).reshape(-1, 2)))
    # Pedals: arms from under the dash, ribbed rubber on steel.
    for x, w, h, y, z in ((-0.470, 0.058, 0.052, 0.815, -0.205), (-0.375, 0.062, 0.052, 0.815, -0.200), (-0.275, 0.046, 0.115, 0.850, -0.245)):
        f = frame((x, y, z), (0, -0.90, 0.44), (0, 0.44, 0.90))
        ribs = Plane(FLAT.f, [Lift(lambda uv: 0.0010 * np.cos(uv[:, 1] * 2 * math.pi / 0.0090))])
        out.append((plate(box2(w, h, 0.005), 0.0050, 0.0010, mat="C_Steel") + panel(ribs, box2(w - 0.006, h - 0.006, 0.004), (), 0.0012, 0.004, 0.0032, mat="C_Mat").move(0, 0, 0.0050)).at(f))
        out.append(sweep(np.array([(x, y + 0.006, z), (x, y + 0.045, z + 0.09), (x, y + 0.040, z + 0.26)]), box2(0.014, 0.008, 0.003, 3), up=(1, 0, 0), step=0.02, mat="C_Spoke"))
    car.add("Cabin_Floor", Geo.join(out), 0.04)


def rear():
    """What lies behind the doors: the posts, the padded sides under the quarter windows, the wall under the rear window, the shelves beside it."""
    out = []
    # The posts between door and quarter window.
    bottom, top = np.array([0.6960, -0.3060, 0.2080]), np.array([0.4980, -0.3920, 0.5240])
    n = unit(np.array([-0.845, 0.0, -0.530]))
    cage = []
    for t in np.linspace(0, 1, 9):
        c = bottom + (top - bottom) * t
        cage.append([c + (0, 0.030, 0) + n * 0.001, c + (0, 0.024, 0) + n * 0.0135, c + (0, -0.026, 0) + n * 0.0135, c + (0, -0.034, 0) + n * 0.001])
    post = loft(cage, [0, 0.008, 0.008, 0], 0.012, (0, 0, 0.2)).lifted(wave(0.0003, 0.12, 91))
    out.append(both(post.sheet(0.014, "C_Hood")))
    # The rails above the quarter windows, to the rear window.
    path = np.array([(0.4965, -0.33, 0.5220), (0.4950, -0.45, 0.5150), (0.4930, -0.612, 0.5020)])
    out.append(both(sweep(spline(path, 0.03), box2(0.052, 0.022, 0.009, 4), up=(0.35, 0, 1), ends="flat", mat="C_Hood")))
    # Under the quarter windows: a black cap, tan leather down to the shelf.
    ys = np.linspace(-0.279, -0.604, 6)
    zq = lambda y: 0.2010 + 0.075 * (-0.29 - y) + 0.0085
    def pane(y):                                                   # its outer edge stood out under the glass
        h = car.shell.ray((0.60, y, zq(y) + 0.002), (1.0, 0, 0), "glass", True)
        return min(0.7200, h[1][0] - 0.0025) if h is not None else 0.7200
    cap = loft([[(0.6860, y, zq(y) - 0.022), (0.6745, y, zq(y) - 0.018), (0.6740, y, zq(y)), (pane(y), y, zq(y) + 0.001)] for y in ys], [0, 0.003, 0.006, 0], 0.014, (0.2, 0, 0.5))
    side = loft([[(0.6400, y, -0.280), (0.6400, y, -0.030), (0.6720, y, zq(y) - 0.024), (0.6875, y, zq(y) - 0.021)] for y in ys], [0, 0.08, 0.012, 0], 0.014, (0, -0.4, 0.1)).lifted(wave(0.0010, 0.2, 92))
    out.append(both(cap.sheet(0.03, "C_Hood") + side.sheet(0.04, "C_Tan")))
    # The trim stands further in than the door does: its front edge is closed.
    edge_ = strip(np.array([[(x, -0.2785, z) for z in (-0.280, -0.150, -0.030, 0.080, zq(-0.279) - 0.022)] for x in (0.6405, 0.6700, 0.7020)]), mat="C_Tan")
    P_ = edge_.P
    inner = P_[:, 0] < 0.645                                      # follows the trim's own line at the top
    P_[inner, 0] = np.interp(P_[inner, 2], [-0.030, zq(-0.279) - 0.022], [0.6405, 0.6720])
    edge_ = edge_ if edge_.normals()[2][:, 1].mean() > 0 else edge_.flip()
    out.append(both(edge_))
    # The wall behind the seats, its shelf under the glass, the trims beside the rear window.
    wall = loft([[(x, -0.590, -0.130), (x, -0.592, 0.188), (x, -0.6000, 0.2030), (x, -0.6120, 0.2030)] for x in np.linspace(-0.675, 0.675, 7)], [0, 0.012, 0.004, 0], 0.03, (0, 0, 0.3)).lifted(wave(0.0010, 0.22, 93))
    out.append(wall.sheet(0.05, "C_Tan") + wall.lifted(Lift(lambda uv: np.full(len(uv), -0.004))).sheet(0.08, "C_Dark").flip())      # and its back, for the eye and the sun behind the engine's grille
    head = loft([[(x, -0.555, 0.540), (x, -0.578, 0.496), (x, -0.5960, 0.481), (x, -0.6120, 0.481)] for x in np.linspace(-0.49, 0.49, 7)], [0, 0.012, 0.004, 0], 0.02, (0, 0, 0.3))
    out.append(head.sheet(0.04, "C_Hood"))
    car.add("Cabin_Lining", Geo.join(out), 0.045)


def over():
    """Sun visors, the lamp console between them, the handbrake beside the driver."""
    car.material("C_Grey", "plastic_fine", 0.33, rough=0.95, bump=0.6)
    out = []
    v = visor(0.340, 0.125, 0.014, 0.026, mat="C_Lining")
    for s_ in (-1, 1):
        out.append(v.at(frame((s_ * 0.275, 0.1630, 0.5235), (0, 0.06, -1), (0, -1, -0.06))))
        out.append(pipe(np.array([(s_ * 0.105, 0.2210, 0.5330), (s_ * 0.120, 0.2205, 0.5300), (s_ * 0.180, 0.2200, 0.5280)]), 0.0040, 10, mat="C_Shroud", ends="round"))
        out.append(block(0.020, 0.026, 0.008, 0.005, 0.002, mat="C_Shroud").at(frame((s_ * 0.103, 0.2190, 0.5390), (0, 0.1, -1), (0, -1, 0))))
    f = frame((0.0, 0.110, 0.5270), (0, 0.10, -1), (0, -1, -0.10))
    o = rounded([(-0.085, -0.095), (0.085, -0.095), (0.070, 0.110), (-0.070, 0.110)], 0.014)
    lamp = lathe(bent([(0.040, -0.002), (0.040, 0.0016), (0.0362, 0.0022), (0.0350, -0.0020), (0.0, -0.0010)], 0.0010, 3), 64, mat="C_Tunnel") + lathe(bent([(0.0340, -0.001), (0.0310, 0.0030), (0.0, 0.0050)], 0.004, 4), 56, mat="C_Lamp")
    car.material("C_Lamp", "plain", (0.80, 0.78, 0.72), rough=0.35, lit=(0.25, 0.24, 0.20))
    small_ = lathe(bent([(0.0130, -0.001), (0.0130, 0.0014), (0.0112, 0.0018), (0.0105, -0.0004), (0.0, 0.0006)], 0.0007, 3), 40, mat="C_Tunnel")
    out.append((panel(FLAT.lifted(wave(0.0003, 0.1, 95)), o, (), 0.0060, 0.030, 0.016, mat="C_Grey") + lamp.move(0, 0.025, 0) + small_.move(-0.045, -0.055, 0) + small_.move(0.045, -0.055, 0)
                + rocker(0.022, 0.012, 7, mat="C_Shroud").geo.move(0, -0.058, 0)).at(f))
    car.add("Cabin_Roof", Geo.join(out), 0.03)
    grip = sweep(spline(np.array([(-0.6130, -0.080, -0.262), (-0.6130, 0.060, -0.246), (-0.6120, 0.190, -0.215), (-0.6110, 0.300, -0.178)]), 0.012), box2(0.022, 0.030, 0.010, 5), up=(0, 0, 1), scale=None, ends="round", round_end=0.007, mat="C_Tan")
    car.add("Cabin_Floor", grip + lathe(bent([(0.0062, 0.0), (0.0062, 0.012), (0.0, 0.0135)], 0.002, 4), 28, mat="C_Chrome").at(frame((-0.6110, 0.3020, -0.1772), (0, 0.95, 0.31))), 0.03)


# --- all of it ----------------------------------------------------------------------------------------------------------------------------------------------------------------
PARTS = {"wheel": lambda: car.steering(W, wheel()), "binnacle": binnacle, "column": column, "mirror": rear_mirror, "wipers": wipers, "dash": dash, "air": air, "pillars": pillars, "roof": roof, "doors": doors, "console": console,
         "seats": seats, "floor": floor, "rear": rear, "over": over}
for name_, make in PARTS.items():
    if not ONLY or name_ in ONLY[0]:
        t0 = time.time()
        make()
        log(f"{name_}: {time.time() - t0:.1f} s")
car.sees({"speed": (shifted(F, -APART, 0, -0.010), 0.053), "revs": (shifted(F, APART, 0, -0.010), 0.053), "oil": (shifted(F, 0, 0.029, -0.008), 0.021), "water": (shifted(F, 0, -0.028, -0.008), 0.021),
          "odometer": (shifted(F, -APART - 0.0035, -0.0405, -0.0060), 0.014)})
car.slice(x=X, name="new", low=(-0.7, -0.45), high=(1.25, 0.65))
car.slice(x=0.30, name="new30", low=(-0.7, -0.45), high=(1.25, 0.65))
# Fewer materials: those that differ by their tone alone wear one, the tone goes into the vertices.
for old, new in {"C_Seam": "C_Thread", "C_TanSeam": "C_Thread", "C_Plate": "C_Face", "C_Mat": "C_Rubber", "C_Mirror": "C_Shroud", "C_Lamp": "C_Legend", "C_Tunnel": "C_Plastic"}.items():
    tone = car.looks[old]["albedo"] / car.looks[new]["albedo"]
    for node in car.nodes.values():
        for i, g in enumerate(node["geo"]):
            if old in g.names:
                p = np.unique(g.T[g.M == g.names.index(old)])
                g.C[p, :3] *= tone
                g.names[g.names.index(old)] = new
                node["geo"][i] = Geo.join([g])
# The dials: the points hidden under the glossy lower thirds would darken the face above them; each point takes what the free upper half has at its distance from the middle.
_age = car._age


def age(made, *rest):
    _age(made, *rest)
    m = made["Cabin_Binnacle"]
    p = np.unique(m["T"][m["M"] == m["names"].index("C_Dials")])
    uv = into(F, m["P"][p])[:, :2]
    for cx, cy, r in ((-APART, 0, DIAL), (APART, 0, DIAL), (0, 0.0293, SMALL), (0, -0.0277, SMALL)):
        d = np.linalg.norm(uv - (cx, cy), axis=1)
        here, free = d < r + 0.002, (d < r + 0.002) & (uv[:, 1] > cy)
        o = np.argsort(d[free])
        steps, light = d[free][o], m["C"][p[free][o], 3]
        rings = np.linspace(0, r, 9)
        level = np.array([np.median(light[np.argsort(np.abs(steps - k))[:9]]) for k in rings])
        m["C"][p[here], 3] = np.interp(d[here], rings, level)


if "Cabin_Binnacle" in car.nodes and not QUICK:
    car._age = age
tuck(car, nodes="Cabin_Lining", only=[((-0.57, 0.08, 0.50), (-0.49, 0.16, 0.57)), ((0.49, 0.08, 0.50), (0.57, 0.16, 0.57))])      # the header's corners over the pillars
car.finish(occlusion=not QUICK, windows=1.0, floor=0.12, floors={"Cabin_Roof": 0.45})
