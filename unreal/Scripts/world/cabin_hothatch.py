"""The hothatch's cabin (Peugeot 205 GTI 1.9, 1984-94), from photographs: charcoal plastics, the square instrument hood that runs into the centre stack with its two vents and three rotary knobs, orange needles,
three-spoke leather wheel, half-leather seats with the red stripe, red carpet.

blender --background --factory-startup --python cabin_hothatch.py [-- quick] [to=<folder>]"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cabin_hatch import *  # noqa: E402,F403
from cabin_old import Old, pick, smooth_box  # noqa: E402
from cabin_tuck import tuck  # noqa: E402

QUICK = "quick" in sys.argv
TO = next((a[3:] for a in sys.argv if a.startswith("to=")), None)
car = start("hothatch")
car.drop(material="set_plastique|uv_moquette|interior", keep_low=(-1.0, -2.6, -0.6), keep_high=(1.0, -0.80, 1.0))      # the old cabin leaves up to the rear seats
X = -0.344
car.seat(eye=(X, -0.345, 0.466))

car.material("C_Skin", "plastic_coarse", (0.0313, 0.0320, 0.0334), rough=1.02)                 # charcoal in the sun; at 0.045 the lid was as pale as the road over it
car.material("C_Module", "plastic_coarse", (0.0367, 0.0380, 0.0407), rough=1.04, bump=0.55)
car.material("C_Hard", "plastic_fine", (0.040, 0.041, 0.043), rough=1.08, bump=0.6)
car.material("C_Small", "plastic_fine", 0.033, rough=0.95, bump=0.35)
car.material("C_Tunnel", "plastic_fine", 0.032, rough=1.2, bump=0.5)
car.material("C_Wheel", "leather_wheel", (0.040, 0.041, 0.043), rough=0.98)
car.material("C_Dimple", "lining_vinyl", (0.040, 0.041, 0.043), rough=0.66, bump=-1.0, specular=0.50, lean=0.55, sheen=1.30)      # as the leather beside it on the rim (cabin_lib.py, DULL)
car.material("C_Pad", "leather_fine", (0.042, 0.043, 0.045), rough=1.05)
car.material("C_Leather", "leather_seat", 0.033)
car.material("C_ClothDark", "cloth_a", (0.050, 0.051, 0.058))
car.material("C_ClothLight", "cloth_a", (0.24, 0.235, 0.225))
car.material("C_Red", "cloth_a", (0.52, 0.030, 0.018))
car.material("C_Thread", "thread", (0.42, 0.018, 0.014))
car.material("C_RedPrint", "plain", (0.50, 0.035, 0.020), rough=0.6)
car.material("C_Carpet", "carpet", (0.36, 0.014, 0.012))
car.material("C_Mat", "carpet", 0.035)
car.material("C_Card", "vinyl", (0.042, 0.043, 0.045), rough=1.02)
car.material("C_Pillar", "plastic_fine", 0.050, rough=1.1, bump=0.6)
car.material("C_Lining", "lining_vinyl", (0.40, 0.40, 0.385))
car.material("C_Visor", "vinyl", (0.335, 0.335, 0.322), rough=0.96, specular=0.32)
car.material("C_Needle", "plain", (0.95, 0.17, 0.02), rough=0.45, lit=(0.9, 0.16, 0.02))

W = frame((X, 0.104, 0.190), (0, -0.9222, 0.3866))             # the wheel's hub, z up the column
F = frame((X, 0.312, 0.2225), (0, -0.940, 0.340))              # the instruments' face, its middle
L = frame((X, 0.250, 0.2235), (0, -0.993, -0.115))             # the hood's lip: its top leans to the driver
GX = np.array([0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.66])
GY = np.array([0.625, 0.617, 0.603, 0.578, 0.549, 0.514, 0.460, 0.415])
end = lambda x: float(smooth((abs(x) - 0.515) / 0.055))


# --- the dashboard's skin -----------------------------------------------------------------------------------------------------------------------------------------------------
def section(x):
    """The skin's corners at x: under edge, front band, shoulder (steeper at the ends, where the vents sit), top to the windscreen."""
    e = end(x)
    return [(x, 0.365, 0.020), (x, 0.287, 0.046), (x, 0.270 + 0.004 * e, 0.128 - 0.018 * e), (x, 0.350 - 0.046 * e, 0.2060 - 0.004 * e), (x, float(np.interp(abs(x), GX, GY)) - 0.007, 0.2335)]


XS = [-0.648, -0.60, -0.56, -0.53, -0.50, -0.40, -0.20, 0.0, 0.20, 0.40, 0.50, 0.53, 0.56, 0.60, 0.648]
bare = loft([section(x) for x in XS], [0, 0.009, 0.026, 0.050, 0], 0.010, ABOVE)
front = lambda pts, s=None: (s or bare).drop([(p[0], 0.0, p[1]) for p in pts], (0, 1, 0))
above = lambda pts, s=None: (s or bare).drop([(p[0], p[1], 0.60) for p in pts], (0, 0, -1))


def side_vent(w, h, seed):
    return vent(w, h, 5, 0.040, -8, 7, 10, 0.0045, 0.0022, 0.007, 0.0135, 0.0030, True, "C_Module", "C_Small", seed=seed)


def dash():
    # The passenger's shelf: an oval hollow in the shoulder, wider to the right.
    shelf = front(evenly(rounded([(0.182, 0.1440), (0.500, 0.1440), (0.522, 0.1560), (0.474, 0.1920), (0.216, 0.1920), (0.182, 0.1720)], [0.012, 0.012, 0.012, 0.026, 0.026, 0.012], True, 8), 0.006, True))
    shelf = shelf if area2(shelf) > 0 else shelf[::-1]
    skin = bare.lifted(wave(0.0005, 0.17, 11))
    ends = []
    for s, k in ((-1, 1), (1, 2)):
        at = front([(s * 0.603, 0.1610)])[0]
        ends.append((side_vent(0.082, 0.060, k), *at))
    holes, geo = fit(skin, ends)
    holes.append(Hole(shelf, 0.0190, 0.0055, floor="C_Skin", wall="C_Skin", arc=5))
    # What stands under the hood and the stack is open.
    lo, hi = front([(-0.520, 0.072)])[0], above([(0.082, 0.400)])[0]
    holes.append(Hole(rect(lo[0], lo[1], hi[0], hi[1], 0.010), 0.004, 0.001))
    # Long slots of the windscreen's air, close to the glass.
    for a, b in ((-0.47, -0.09), (-0.05, 0.20), (0.23, 0.50)):
        x = np.linspace(a, b, 40)
        g = np.interp(np.abs(x), GX, GY)
        o = above(np.vstack([np.c_[x, g - 0.066], np.c_[x, g - 0.056][::-1]]))
        holes.append(Hole(rounded(o, 0.003, True, 3), 0.012, 0.0012, floor="C_Dark"))
    whole = rect(0.0015, 0.0015, bare.U - 0.0015, bare.V - 0.001, 0.004)
    # The rubber lip between the dashboard and the windscreen.
    x = np.linspace(-0.640, 0.640, 90)
    car.add("Cabin_Dash", pipe(np.stack([x, np.interp(np.abs(x), GX, GY) - 0.009, np.full(len(x), 0.2350)], 1), 0.0042, 8, mat="C_Rubber"))
    car.add("Cabin_Dash", panel(skin, whole, holes, 0.0025, 0.012, 0.0085, mat="C_Skin") + geo, 0.012)
    # The lamp's height wheel under the left vent.
    f = bare.frame(*front([(-0.603, 0.0960)])[0])
    dial_ = lathe(bent([(0.0150, 0.0002), (0.0147, 0.0014), (0.0128, 0.0016), (0.0122, -0.0010)], 0.0005, 3), 60, mat="C_Small") + sheet2(circle(0.0123, 40), mat="C_Tunnel", z=0.0004)
    dial_ += block(0.0048, 0.0220, 0.0090, 0.0020, 0.0012, mat="C_Small").move(0, 0, 0.0003) + text("0  1  2  3", 0.0022, "arialbd").move(0, 0.0175, 0.0002)
    car.add("Cabin_Dash", dial_.at(f))
    # The glove box under it, its lid with a lock; the driver's lower cover.
    for x0, x1, lid in ((0.122, 0.640, True), (-0.640, -0.122, False)):
        low = loft([[(x, 0.292, 0.0400), (x, 0.300, -0.0100), (x, 0.350, -0.1150), (x, 0.430, -0.1350)] for x in np.linspace(x0, x1, 6)], [0, 0.03, 0.03, 0], 0.012, (0, -1, 0)).lifted(wave(0.0005, 0.18, 12 + lid))
        v = lambda z: float(low.find((0.5 * (x0 + x1), 0.30, z))[1])
        top = max(v(0.038), v(-0.10))
        o = low.whole(0.001, 0.005)
        parts = Geo.join([])
        hole = []
        if lid:
            c = np.array(low.find((0.300, 0.298, 0.008)))
            latch = panel(FLAT, box2(0.074, 0.026, 0.004), [Hole(box2(0.036, 0.016, 0.003) + (0.012, 0), 0.012, 0.0010, floor="C_Dark")], 0.0012, 0.006, 0.010, mat="C_Small") + lock(0.0066, "C_Steel", "C_Small").geo.move(-0.022, 0, 0.0008)
            hole = [Hole(box2(0.0748, 0.0268, 0.0044) + c, 0.004, 0.0008)]
            parts = latch.at(low.frame(*c, out=0.0006))
        car.add("Cabin_Dash", panel(low, o, hole, 0.003, 0.010, 0.014, mat="C_Hard") + parts)
        for x, way in ((x0, -1), (x1, 1)):
            cheek = sheet2(rounded((lambda q: q if area2(q) > 0 else q[::-1])(np.array([(0.2925, 0.0400), (0.3010, -0.0100), (0.3500, -0.1130), (0.4300, -0.1340), (0.5200, -0.1340), (0.5200, 0.0400)]) * (way, 1)), 0.004, True, 3), mat="C_Hard").split(0.03)
            car.add("Cabin_Dash", cheek.at(frame((x - way * 0.0012, 0, 0), (way, 0, 0), (0, 0, 1))))


# --- the instruments' hood, its foot, the stack's face with vents and knobs ---------------------------------------------------------------------------------------------------------
def opening():
    p = [(-0.186, -0.0720), (0.186, -0.0720), (0.178, 0.0720), (-0.178, 0.0720)]
    return evenly(rounded(p, [0.016, 0.016, 0.022, 0.022], True, 6), 0.006, True)


def module():
    """One moulding: under the instruments and over to the stack; its plate runs back to the windscreen with a slanting edge."""
    f = lambda x: [(x, 0.345, 0.012), (x, 0.284, 0.040), (x, 0.258, 0.128), (x, 0.292, 0.2300), (x, 0.520, 0.2380)]
    s = loft([f(x) for x in (-0.158, -0.08, 0.0, 0.06, 0.104)], [0, 0.010, 0.035, 0.012, 0], 0.010, ABOVE).lifted(wave(0.0004, 0.12, 21))
    f2 = lambda pts: s.drop([(p[0], 0.0, p[1]) for p in pts], (0, 1, 0))
    a2 = lambda pts: s.drop([(p[0], p[1], 0.6) for p in pts], (0, 0, -1))
    low = f2([(-0.156, 0.044), (0.102, 0.044)])
    top = a2([(0.102, 0.318), (0.040, 0.390), (-0.060, 0.455), (-0.156, 0.505)])
    o = rounded(np.vstack([low, top]), [0.004, 0.012, 0.020, 0.05, 0.05, 0.004], True, 7)
    things = [(side_vent(0.0940, 0.0650, 3), *f2([(-0.0790, 0.1860)])[0]), (side_vent(0.0940, 0.0650, 4), *f2([(0.0330, 0.1860)])[0])]
    knobs = [f2([(x, 0.0890)])[0] for x in (-0.0910, -0.0170, 0.0570)]
    holes, geo = fit(s, things)
    # A pressed line round the vents' field and one round the knobs'.
    v0, v1 = float(f2([(0, 0.1400)])[0][1]), float(f2([(0, 0.0500)])[0][1])
    line = np.array([(o[:, 0].min() + 0.004, v0), (o[:, 0].max() - 0.004, v0)])
    skin = s.lifted(groove(line, 0.0012, 0.0010))
    for i, c in enumerate(knobs):
        holes.append(Hole(circle(0.0252, 60) + c, 0.010, 0.0010))
        at = skin.frame(*c)
        turn = (52, -46, 34)[i]
        k = lathe(bent([(0.0249, -0.0085), (0.0249, -0.0010), (0.0240, 0.0005), (0.0205, 0.0002), (0.0195, -0.0012), (0.0, -0.0012)], 0.0010, 3), 72, mat="C_Small")
        grip = slab(rounded([(-0.0062, -0.0225), (0.0062, -0.0225), (0.0072, 0.0190), (0.0, 0.0238), (-0.0072, 0.0190)], 0.0022, True, 5), -0.004, 0.0135, 0.0022).mesh(0.0011, "C_Small")
        k += grip + ribbon([(0, 0.0215), (0, 0.0090)], 0.0011, z=0.01358)
        geo += k.turn(-turn, (0, 0, 1)).at(at)
        # The print round it.
        arcs = {0: [(-150, 150, "C_Legend")], 1: [(-150, 150, "C_Legend")], 2: [(-140, 60, "C_RedPrint"), (75, 120, "C_Blue")]}[i]
        for a0, a1, mat in arcs:
            r = 0.0287
            t = np.radians(np.arange(a0, a1 + 1, 3.0))
            geo += wrapped(ribbon(np.stack([r * np.sin(t), r * np.cos(t)], 1), 0.0010, mat=mat), skin, c[0], c[1])
        signs = {0: (("up", -120), ("screen", 0), ("down", 122)), 1: (("recirc", -128), ("snow", 0), ("fan", 125)), 2: ()}[i]
        for name, a in signs:
            t = math.radians(a)
            geo += wrapped(icon(name, 0.0062).move(0.0347 * math.sin(t), 0.0347 * math.cos(t)), skin, c[0], c[1])
    car.add("Cabin_Dash", panel(skin, o, holes, 0.0045, 0.050, 0.0085, arc=5, mat="C_Module") + geo, 0.012)
    # The foot under the instruments.
    g = lambda x: [(x, 0.345, 0.012), (x, 0.284, 0.040), (x, 0.257, 0.124), (x, 0.262, 0.1490), (x, 0.330, 0.1560)]
    b = loft([g(x) for x in np.linspace(-0.546, -0.1590, 6)], [0, 0.010, 0.030, 0.010, 0], 0.010, (0, -2, 0.3)).lifted(wave(0.0004, 0.14, 22))
    car.add("Cabin_Dash", panel(b, b.whole(0.001, 0.006), (), 0.0040, 0.030, 0.011, mat="C_Module"))


OIL_AT, FUEL_AT, TEMP_AT, WATER_AT = np.array([-0.1420, 0.0145]), np.array([-0.1480, -0.0405]), np.array([0.1480, 0.0145]), np.array([0.1420, -0.0405])
SPEED_AT, REVS_AT = np.array([-0.0690, -0.0040]), np.array([0.0690, -0.0040])
SPEED, REVS = swing(0, 220, 203, 516), swing(0, 7, 238, 482)
OILP, FUEL, OILT, WATER = swing(0, 6, -50, 52), swing(0, 1, -46, 48), swing(50, 150, -48, 50), swing(40, 130, -50, 50)
WHITE, RED, GREY = "#e4e2dc", "#d8321c", "#3a3c3f"


def instruments(deep):
    o = deep_plate(deep, F)
    d = Picture(car, "dials", 0.376, 0.150, 4096, "#121315", 0.26, 0.010)
    font = "verdanab"
    # Fields: the faces are one black sheet, parted by hair lines.
    for x in (-0.1130, -0.0190, 0.0190, 0.1130):
        d.line([(x, -0.070), (x, 0.070)], 0.0006, "#050506")
        d.line([(x + 0.0005, -0.070), (x + 0.0005, 0.070)], 0.00025, "#2b2d30")
    # Speed.
    x, y = SPEED_AT
    r = 0.0460
    d.ticks(x, y, r - 0.0052, r, SPEED(np.arange(0, 221, 20)), 0.0015, WHITE)
    d.ticks(x, y, r - 0.0040, r, SPEED(np.arange(10, 221, 20)), 0.0009, WHITE)
    d.figures(x, y, r - 0.0118, range(20, 221, 20), SPEED, 0.0047, WHITE, font, squeeze=0.90)
    d.words("km/h", x, y - 0.0275, 0.0026, WHITE, "verdana")
    d.shape(box2(0.0370, 0.0068, 0.0006) + (x, y + 0.0165), "#050505", 0.5).shape(box2(0.0235, 0.0068, 0.0006) + (x, y - 0.0160), "#050505", 0.5)
    d.disc(x + 0.0190, y - 0.0160, 0.0016, "#050505", 0.5)
    # Revolutions.
    x, y = REVS_AT
    d.ticks(x, y, r - 0.0052, r, REVS(np.arange(0, 6.1, 1)), 0.0015, WHITE)
    d.ticks(x, y, r - 0.0040, r, REVS(np.arange(0.5, 6.1, 1)), 0.0009, WHITE)
    d.arc(x, y, r - 0.0024, REVS(6.3), REVS(7), 0.0048, RED)
    d.figures(x, y, r - 0.0122, range(0, 8), REVS, 0.0052, WHITE, font, squeeze=0.90, by=10)
    d.words("tr/min x 100", x, y - 0.0285, 0.0026, WHITE, "verdana")
    # The column of tell-tales.
    d.shape(box2(0.0300, 0.1080, 0.0015) + (0, -0.003), "#17181b", 0.3)
    d.words("STOP", 0, 0.0420, 0.0034, "#3b1c1a", "arialbd")
    for i, name in enumerate(("brake", "oil", "battery", "belt", "dip", "beam", "fog")):
        d.line([(-0.0145, 0.0355 - i * 0.0132), (0.0145, 0.0355 - i * 0.0132)], 0.0003, "#26282b")
        d.icon(name, 0, 0.0290 - i * 0.0132, 0.0056, GREY)
    # Four small ones.
    for c, scale, marks, sign, hot, words in ((OIL_AT, OILP, np.linspace(0, 6, 7), "oil", None, ()), (FUEL_AT, FUEL, np.linspace(0, 1, 7), "fuel", None, ((0, "R"), (0.5, "1/2"), (1, "4/4"))),
                                              (TEMP_AT, OILT, np.linspace(50, 150, 7), "oil", None, ()), (WATER_AT, WATER, np.linspace(40, 120, 7), "temp", (121, 129), ())):
        big = marks[::3]
        d.ticks(*c, 0.0212, 0.0262, scale(marks), 0.0007, WHITE).ticks(*c, 0.0205, 0.0262, scale(big), 0.0012, WHITE)
        if hot:
            d.arc(*c, 0.0238, float(scale(hot[0])), float(scale(hot[1])), 0.0050, RED)
        for v, s in words:
            k = math.radians(float(scale(v)))
            d.words(s, c[0] + 0.0160 * math.sin(k), c[1] + 0.0160 * math.cos(k), 0.0025, WHITE, "arial")
        d.icon(sign, c[0] - 0.0170, c[1] - 0.0070, 0.0050, WHITE)
    d.done(lit=(0.55, 0.75, 0.55))
    car.add("Cabin_Dash", d.face(clip2(clip2(o, (0, 0.0745), (0, -1)), (0, -0.0745), (0, 1)), z=0.0).at(F))
    # A black frame round the sheet, where the cover sits.
    car.add("Cabin_Dash", panel(Plane(shifted(F, z=0.0030)), o, [Hole(offset(o, -0.0065), 0.003, 0.0008)], 0.0006, 0.003, 0.010, mat="C_Tunnel"))
    # Needles: orange tapering bars from under black caps.
    long_ = needle(0.0395, 0.0, 0.0034, 0.0016, 0.0010, 0.0082, 0.0060, 0.0030, hub_mat="C_Small")
    small = needle(0.0222, 0.0, 0.0028, 0.0014, 0.0009, 0.0068, 0.0048, 0.0024, hub_mat="C_Small")
    car.needle("speed_kmh", shifted(F, *SPEED_AT), long_, table(SPEED, 0, 220))
    car.needle("rpm", shifted(F, *REVS_AT), long_, table(REVS, 0, 7))
    car.needle("oil_pressure", shifted(F, *OIL_AT), small, table(OILP, 0, 6))
    car.needle("fuel", shifted(F, *FUEL_AT), small, table(FUEL, 0, 1))
    car.needle("oil_temp", shifted(F, *TEMP_AT), small, table(OILT, 50, 150))
    car.needle("water", shifted(F, *WATER_AT), small, table(WATER, 40, 130))
    car.live("odo", shifted(F, SPEED_AT[0], SPEED_AT[1] + 0.0165, 0.0003), 0.0350, 0.0050)
    car.live("trip", shifted(F, SPEED_AT[0], SPEED_AT[1] - 0.0160, 0.0003), 0.0216, 0.0054)


# --- the steering wheel ------------------------------------------------------------------------------------------------------------------------------------------------------------
def wheel():
    arms = [(-11, 0.104, 0.058), (191, 0.104, 0.058), (270, 0.104, 0.066)]
    leather, field = rim(0.1840, 0.0137, 0.0147, [Stub(a, reach, w, 0.0165, 0.022, -0.010) for a, reach, w in arms], waves=(0, 0.0), seam=12.0, thread=0.00070, pitch=0.0050, seed=4, thread_mat="C_Dark", band=0.004, voxel=0.0023)
    # The spokes' moulded part, dimpled like a golf ball.
    made = [leather]
    for a, reach, w in arms:
        c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
        o = np.array([(0.052, -0.040), (reach + 0.001, -w / 2 - 0.0005), (reach + 0.001, w / 2 + 0.0005), (0.052, 0.040)])
        f = panel(Plane(np.eye(4), [Lift(lambda uv: 0.0050 * (1 - np.clip(np.abs(uv[:, 1]) / 0.036, 0, 1) ** 2.5))]), rounded(o, 0.003, True, 4), (), 0.0050, 0.014, 0.008, mat="C_Dimple")
        made.append(f.move(0, 0, -0.0075).turn(a))
    # The pad: a soft hexagon with a flat plate let in and the letters in red outline.
    o = rounded([(-0.0880, 0.0080), (-0.0800, -0.0300), (-0.0440, -0.0800), (0.0440, -0.0800), (0.0800, -0.0300), (0.0880, 0.0080), (0.0640, 0.0560), (-0.0640, 0.0560)], [0.020, 0.024, 0.020, 0.020, 0.024, 0.020, 0.020, 0.020], True, 8)
    top = lambda uv: 0.0070 * (1 - np.clip(np.hypot(uv[:, 0] / 0.102, uv[:, 1] / 0.084), 0, 1) ** 2.2)
    plate_o = rounded([(-0.0520, -0.0130), (-0.0400, -0.0310), (0.0400, -0.0310), (0.0520, -0.0130), (0.0520, 0.0130), (0.0400, 0.0310), (-0.0400, 0.0310), (-0.0520, 0.0130)], 0.006, True, 5) + (0, -0.006)
    base = 0.0070
    skin = Plane(shifted(np.eye(4), z=base), [Lift(top), wave(0.0002, 0.06, 5)])
    made.append(panel(skin, evenly(o, 0.0045, True), [Hole(evenly(plate_o, 0.004, True), 0.0022, 0.0010)], 0.0090, 0.036, 0.007, arc=7, mat="C_Pad"))
    inner = Plane(shifted(np.eye(4), z=base - 0.0010), [Lift(top)])
    made.append(panel(inner, offset(plate_o, -0.0006), (), 0.0008, 0.002, 0.008, mat="C_Small"))
    letters = ([(0.2, 1), (0, 0.8), (0, 0.2), (0.2, 0), (1.15, 0), (1.15, 0.62), (0.6, 0.62), (0.6, 0.42), (0.85, 0.42), (0.85, 0.28), (0.38, 0.28), (0.32, 0.34), (0.32, 0.66), (0.38, 0.72), (1.15, 0.72), (1.15, 1)],
               [(1.25, 1), (1.25, 0.72), (1.55, 0.72), (1.55, 0), (1.87, 0), (1.87, 0.72), (2.17, 0.72), (2.17, 1)], [(2.27, 1), (2.27, 0), (2.59, 0), (2.59, 1)])
    for q in letters:
        q = np.array(q)
        q = np.stack([(q[:, 0] + 0.22 * q[:, 1] - 1.40) * 0.0250, (q[:, 1] - 0.5) * 0.0250], 1)
        made.append(wrapped(ribbon(evenly(rounded(q, 0.0012, True, 3), 0.003, True), 0.0013, True, "C_RedPrint"), inner, 0.0, -0.006, out=0.0003))
    made.append(lathe(bent([(0.050, -0.090), (0.050, -0.030), (0.040, -0.022)], 0.006), 64, mat="C_Hard"))
    g = Geo.join(made)
    for k in (28, 152, 205, -25):
        g = g.worn((0.168 * math.cos(math.radians(k)), 0.168 * math.sin(math.radians(k)), 0.010), 0.055, 1.6)
    return g


def column():
    o = rounded([(-0.050, -0.062), (0.050, -0.062), (0.056, 0.022), (-0.056, 0.022)], [0.014, 0.014, 0.010, 0.010], True, 6)
    made = plate(o, 0.170, 0.0050, (), 0.014, arc=5, mat="C_Hard").move(0, 0, -0.048)
    made += Geo.join([sweep(np.array([(s * 0.0545, -0.010, -0.052), (s * 0.0545, -0.010, -0.21)]), box2(0.0012, 0.0012, 0.0003), up=(1, 0, 0), mat="C_Dark") for s in (-1, 1)])
    for s, signs, up_ in ((-1, (("dip", -0.010), ("beam", 0.004)), 0.004), (1, (("wiper", -0.008), ("washer", 0.008)), 0.020)):
        path = [(s * 0.045, 0.002, -0.080), (s * 0.075, 0.004 + up_ * 0.4, -0.079), (s * 0.105, 0.006 + up_ * 0.8, -0.077), (s * 0.172, 0.010 + up_ * 1.5, -0.072)]
        say = Geo.join([icon(n, 0.0060).move(q if s > 0 else -q, 0, 0) for n, q in signs])
        made += stalk(path, 0.0070, 0.060, 0.0105, 0.9, mat="C_Small", grip="C_Small", legend=say)
    made += (lock(0.0150, "C_Small", "C_Small", key=True, turn=10).geo).at(frame((0.062, -0.030, -0.085), (1, 0, 0.5), (0, 1, 0)))
    car.add("Cabin_Dash", made.at(W), 0.012)


# --- the lower stack and the console -----------------------------------------------------------------------------------------------------------------------------------------------
def radio():
    w, h = 0.1820, 0.0530
    d = Picture(car, "radio", 0.060, 0.0145, 1024, "#0c1411", 0.25)
    d.words("98.5", 0.004, 0.0, 0.0085, "#58d68a", "digital").words("FM", -0.0225, 0.0025, 0.0030, "#58d68a", "arialbd").words("ST", -0.0225, -0.0030, 0.0025, "#58d68a", "arialbd").words("MHz", 0.0245, -0.0025, 0.0024, "#58d68a", "arialbd")
    d.done(lit=1.0)
    slot = Hole(rounded(box2(0.1020, 0.0120, 0.0015) + (0, 0.0140), 0.0015), 0.006, 0.0008, floor="C_Dark")
    made = panel(FLAT, box2(w, h, 0.0030), [slot, Hole(box2(0.0610, 0.0155, 0.001) + (0.0, -0.0040), 0.0012, 0.0005)], 0.0012, 0.010, 0.010, mat="C_Small") + d.face(box2(0.0605, 0.0150, 0.0005) - (0, 0)).move(0, -0.0040, -0.0010)
    for s in (-1, 1):
        made += (knob(0.0095, 0.0130, 36, 0.0004, 0.0010, 0.94, "line", 0.0030, "C_Small").geo).move(s * 0.0730, 0.0040, 0)
    for i in range(6):
        made += button(0.0125, 0.0070, 0.0020, 0.0010, 0.0005, 0.0002, 0.0004, 0.004, "C_Small", text(str(i + 1), 0.0026)).geo.move(-0.0375 + i * 0.0150, -0.0190, 0)
    made += text("STEREO", 0.0026, "arialbd").move(0.066, 0.0215, 0.0001) + text("AUTOREVERSE", 0.0017, "arial").move(-0.066, 0.0215, 0.0001)
    return Fitting(made, Hole(box2(w - 0.002, h - 0.002, 0.002), 0.012, 0.0008, floor="C_Dark"))


def stack():
    path = [(0.330, 0.050), (0.322, 0.026), (0.352, -0.158), (0.335, -0.195), (0.290, -0.214), (0.190, -0.222), (0.060, -0.222), (-0.090, -0.226), (-0.160, -0.330)]
    w = [0.110, 0.112, 0.103, 0.100, 0.099, 0.096, 0.094, 0.092, 0.090]
    # The face and the console in one run, their sides below it.
    top = loft([[(a * k, y, z) for y, z in path] for k in (-1, 0, 1) for a in ()] or [[(k * w[i], y, z) for i, (y, z) in enumerate(path)] for k in (-1.0, -0.4, 0.4, 1.0)], [0, 0.006, 0.05, 0.05, 0.06, 0.05, 0.05, 0.03, 0], 0.012, (0, -0.4, 1.0)).lifted(wave(0.0004, 0.16, 31))
    at = lambda x, y, z: np.array(top.find((x, y, z)))
    fr = top.frame(*at(0, 0.335, -0.06))
    turn = 0 if fr[2, 1] > 0 else 180
    things = []
    for i, name in enumerate(("horn", "hazard", "rear", "fog")):
        b = lathe(bent([(0.0130, -0.004), (0.0128, 0.0022), (0.0112, 0.0030), (0.0, 0.0034)], 0.0008, 3), 48, mat="C_Small") + icon(name, 0.0070).move(0, 0.0038, 0.0034).tint(*((1, 0.25, 0.15) if name == "hazard" else (0.9, 0.85, 0.7)))
        b += Geo.join([lathe([(0.0011, 0.0032), (0.0009, 0.0040), (0.0, 0.0042)], 8, mat="C_Small").move(q * 0.0030, -0.0035 - r * 0.0028, 0) for r in range(2) for q in range(-2, 3)])
        things.append((Fitting(b, circle(0.0134, 48)), *at(-0.066 + i * 0.044, 0.324, 0.0100), turn))
    things.append((radio(), *at(0, 0.343, -0.1220), turn))
    lid = panel(Plane(np.eye(4), [wave(0.0002, 0.05, 3)]), box2(0.0890, 0.0560, 0.003), (), 0.0012, 0.004, 0.010, mat="C_Hard")
    tab = panel(FLAT, rounded([(-0.018, 0.012), (-0.014, -0.012), (0.014, -0.012), (0.018, 0.012)], 0.003), (), 0.0015, 0.002, 0.008, mat="C_Small").move(0, 0.010, 0.0016) + Geo.join([block(0.0016, 0.0050, 0.0008, 0.0006, 0.0004, mat="C_Small").move(q * 0.0030, 0.002, 0.0016) for q in range(-3, 4)])
    for x, g in ((-0.0465, lid + tab), (0.0465, lid)):
        things.append((Fitting(g, Hole(box2(0.0900, 0.0570, 0.003), 0.008, 0.0008, floor="C_Dark")), *at(x, 0.332, -0.0480), turn))
    holes, geo = fit(top, things)
    # The coin tray, the lever's well.
    tray = np.array([at(x, y, -0.219) for x, y in ((-0.066, 0.225), (0.066, 0.225), (0.066, 0.170), (-0.066, 0.170))])
    well = np.array([at(x, y, -0.222) for x, y in ((-0.062, 0.070), (0.062, 0.070), (0.056, -0.060), (-0.056, -0.060))])
    ccw = lambda q: q if area2(q) > 0 else q[::-1]
    holes += [Hole(rounded(ccw(tray), 0.007, True, 5), 0.016, 0.0020, floor="C_Rubber"), Hole(rounded(ccw(well), 0.014, True, 6), 0.012, 0.0025, floor="C_Dark")]
    car.add("Cabin_Console", panel(top, top.whole(0.001, 0.004), holes, 0.0040, 0.012, 0.012, mat="C_Skin") + geo, 0.015)
    prof = np.array([(0.560, 0.046)] + [(y + 0.001, z - 0.003) for y, z in path[1:-1]] + [(-0.105, -0.335), (0.560, -0.335)])
    prof = prof if area2(prof) > 0 else prof[::-1]
    zs, ws = [q[1] for q in path[1:-1]][::-1], w[1:-1][::-1]
    for s_ in (-1, 1):
        wall = facing(sheet2(evenly(prof, 0.02, True), mat="C_Hard").split(0.03).at(frame((0, 0, 0), (s_, 0, 0), (0, 0, 1))), (s_, 0, 0))
        if wall.P[:, 1].mean() < 0:
            wall = wall.map(lambda q: q * (1, -1, 1)).flip()
        wall = facing(wall.map(lambda q, s_=s_: np.c_[s_ * (np.interp(q[:, 2], [-0.335, *zs], [ws[0] + 0.012, *ws]) - 0.0015), q[:, 1:]]), (s_, 0, 0))
        car.add("Cabin_Console", wall)
    # The lever: leather gaiter with red seams, a black rod, the egg-shaped knob with its red cap.
    f = frame((0.0, 0.010, -0.222), (0, 0, 1), (0, 1, 0))
    g = boot(rounded([(-0.060, -0.066), (0.060, -0.066), (0.060, 0.062), (-0.060, 0.062)], 0.014, True, 7), 0.0130, 0.085, 4, 0.0055, (0.0, -0.010), 96, 5, "C_Pad")
    base, tip = np.array([0.0, -0.010, 0.060]), np.array([0.0, -0.030, 0.232])
    way = unit(tip - base)
    g += pipe(np.array([base, tip]), 0.0068, 20, up=(1, 0, 0), mat="C_Small")
    k = lathe(bent([(0.0085, 0.0), (0.0140, 0.006), (0.0225, 0.030), (0.0225, 0.044), (0.0165, 0.056)], [0, 0.006, 0.020, 0.014, 0], 6), 60, mat="C_Pad") + lathe(bent([(0.0166, 0.0555), (0.0160, 0.0580), (0.0, 0.0612)], [0, 0.0012, 0], 4), 60, mat="C_RedPrint")
    k += text("1.9", 0.0065, "ariali", "C_Legend").move(0, 0, 0.0606)
    g += k.at(frame(tip - way * 0.012, way, (0, 1, 0)))
    car.add("Cabin_Console", g.at(f), 0.012)
    # The handbrake between the seats.
    a, b = np.array([0.0, -0.250, -0.215]), np.array([0.0, -0.060, -0.110])
    way = unit(b - a)
    car.add("Cabin_Console", pipe(np.array([a + way * t for t in np.linspace(0.05, 0.20, 10)]), np.array([0.012, 0.0145, 0.015, 0.0155, 0.0155, 0.0155, 0.0155, 0.015, 0.0145, 0.013]), 26, up=(1, 0, 0), ends="round", mat="C_Small")
            + pipe(np.array([b - way * 0.014, b + way * 0.004]), 0.0062, 20, up=(1, 0, 0), ends="round", mat="C_Chrome") + pipe(np.array([a, a + way * 0.06]), 0.0085, 16, up=(1, 0, 0), mat="C_Small")
            + block(0.070, 0.170, 0.030, 0.012, 0.006, mat="C_Hard").at(frame((0, -0.235, -0.245), (0, 0, 1), (0, 1, 0))))


# --- the doors ----------------------------------------------------------------------------------------------------------------------------------------------------------------------
BELT = lambda y: float(np.interp(y, [-0.78, -0.40, 0.0, 0.40], [0.247, 0.240, 0.231, 0.223]))


def door():
    def sec(y):
        k = 0.012 * float(smooth((y - 0.20) / 0.06))                       # beside the dashboard the card stands back
        z = BELT(y)
        return [(-0.6735, y, z - 0.002), (-0.6700, y, z + 0.0085), (-0.6440 - k, y, z + 0.0080), (-0.6385 - k, y, z - 0.030), (-0.6430 - k, y, 0.060), (-0.6430 - k, y, -0.105), (-0.6250 - k, y, -0.128), (-0.6240 - k, y, -0.325)]
    s = loft([sec(y) for y in (0.44, 0.34, 0.25, 0.21, 0.10, -0.05, -0.25, -0.50, -0.79)], [0, 0.004, 0.012, 0.03, 0.05, 0.010, 0.010, 0], 0.012, (0.0, 0.0, 0.1))
    find = lambda y, z: np.array(s.find((-0.641, y, z)))
    sgn = 1 if find(-0.5, 0.0)[0] > find(0.3, 0.0)[0] else -1
    zup = 1 if find(-0.1, 0.15)[1] > find(-0.1, 0.0)[1] else -1
    box = lambda y0, y1, z0, z1, r=0.004: rounded((lambda q: q if area2(q) > 0 else q[::-1])(np.array([find(y0, z0), find(y1, z0), find(y1, z1), find(y0, z1)])), r, True, 5)
    line = lambda pts: np.array([find(*p) for p in pts])
    vlow = find(-0.1, -0.1175)[1]
    # The vinyl card: pressed ribs, the red stripe let in, handle and pull.
    ribs = [groove(line([(0.110, z), (-0.76, z)]), 0.0022, 0.0045) for z in (0.142, -0.030)] + [groove(line([(0.110, 0.215), (0.110, -0.110)]), 0.0022, 0.004)]
    lifts = [*ribs, wave(0.0006, 0.2, 41)]
    skin = s.lifted(*lifts)
    e0, e1 = sorted((find(0.436, 0.0)[0], find(-0.784, 0.0)[0]))
    lo, hi = (vlow + 0.0005, s.V - 0.001) if zup > 0 else (0.001, vlow - 0.0005)
    stripe = box(0.088, -0.760, 0.174, 0.190, 0.0070)
    recess = box(0.056, -0.052, 0.076, 0.128, 0.008)
    slots = [box(0.232, 0.128, z, z + 0.0052, 0.0022) for z in np.arange(-0.020, 0.178, 0.0105)]
    holes = [Hole(stripe, 0.0035, 0.0010, floor="C_Dark"), Hole(recess, 0.016, 0.0020, floor="C_Tunnel", wall="C_Small"), *[Hole(q, 0.006, 0.0008, floor="C_Dark") for q in slots]]
    made = panel(skin, rect(e0, lo, e1, hi, 0.004), holes, 0.0030, 0.008, 0.013, mat="C_Card")
    made += panel(s.lifted(*lifts, Lift(lambda uv: np.full(len(uv), -0.0008)), pad(stripe, 0.0012, 0.004)), offset(stripe, -0.0008), (), 0.0008, 0.003, 0.010, mat="C_Red")
    f = s.frame(*find(0.002, 0.102))
    f = shifted(f, spin=0 if f[2, 1] > 0 else 180)
    flip = 1 if f[1, 0] > 0 else -1                                              # which way along the face is ahead
    ring = panel(Plane(np.eye(4)), box2(0.118, 0.062, 0.010), [Hole(box2(0.104, 0.048, 0.007), 0.004, 0.001)], 0.0020, 0.003, 0.010, mat="C_Small")
    lever = slab(rounded([(-0.040, -0.008), (0.030, -0.010), (0.034, 0.010), (-0.040, 0.007)], 0.005, True, 5), 0.0, 0.0085, 0.0028).mesh(0.0015, "C_Small").move(-0.004 * flip, -0.004, -0.004)
    made += (ring.move(0, 0, 0.0022) + lever).at(f)
    # The pull: a long block with a hollow.
    pull = slab(rounded([(-0.150, -0.030), (0.150, -0.030), (0.158, 0.0), (0.142, 0.026), (-0.150, 0.014)], [0.014, 0.014, 0.01, 0.012, 0.012], True, 6), -0.004, 0.040, 0.010)
    pull = pull.cut(slab(rounded([(-0.100, 0.002), (0.105, 0.004), (0.105, 0.060), (-0.100, 0.060)], 0.008, True, 5), 0.004, 0.030, 0.004), 0.003).mesh(0.0030, "C_Card")
    pf = s.frame(*find(-0.230, 0.030))
    pf = shifted(pf, spin=0 if pf[2, 1] > 0 else 180)
    made += (pull if flip > 0 else pull.mirror(0)).at(pf)
    # Red carpet below.
    a, b = (0.001, vlow - 0.0010) if zup > 0 else (vlow + 0.0010, s.V - 0.001)
    made += panel(s.lifted(wave(0.0012, 0.16, 43)), rect(e0, a, e1, b, 0.004), (), 0.0040, 0.006, 0.018, mat="C_Carpet")
    ys = np.arange(-0.77, 0.345, 0.02)
    p = np.stack([np.full(len(ys), -0.6695), ys, [BELT(y) + 0.0070 for y in ys]], 1)
    made += seal(p, (0.25, 0, 1), 0.0045, 0.010)
    return made + corner()


def corner():
    """The black triangle before the door's window with the outer mirror's lever: close to the pane, its edge rolled back to it, its long side under the pillar's rubber."""
    cols = ((0.1660, 0.3920), (0.2000, 0.3680), (0.2600, 0.3200), (0.3200, 0.2740), (0.3800, 0.2480), (0.4350, 0.2380))
    s = loft([[(-0.6290 + 0.331 * (z - 0.361) + 0.0090 + 0.040 * (0.361 - z), y, z) for z in np.linspace(0.2280, top, 5)] for y, top in cols], 0, 0.010, (0, 0, 0.35)).lifted(wave(0.0003, 0.1, 44))
    made = panel(s, s.whole(0.001, 0.005), (), 0.0065, 0.011, 0.010, mat="C_Hard")
    c = np.array(s.find((-0.650, 0.236, 0.2700)))
    f = s.frame(*c)
    f = shifted(f, spin=-math.degrees(math.atan2(f[2, 0], f[2, 1])))
    made += block(0.0520, 0.0260, 0.0045, 0.0125, 0.0016, dish=0.0008, mat="C_Small").at(f)
    way = unit(f[:3, 2] + np.array([0, -0.45, 0.10]))
    a = f[:3, 3] + f[:3, 2] * 0.002
    stem = lathe(bent([(0.0062, 0.0), (0.0048, 0.0060), (0.0042, 0.0140), (0.0062, 0.0160), (0.0062, 0.0420), (0.0048, 0.0455), (0.0, 0.0462)], [0, 0.002, 0.0006, 0.0006, 0.002, 0.002, 0], 4), 32, mat="C_Small", wobble=lambda q, r, z: r - 0.0007 * ((z > 0.018) & (z < 0.041) & (np.sin(z * 2 * math.pi / 0.0030) > 0.2)))
    return made + stem.at(frame(a, way, (0, 0, 1)))


# --- round the windows, the roof ------------------------------------------------------------------------------------------------------------------------------------------------------
SY = [-0.22, -0.16, -0.10, -0.04, 0.02, 0.08, 0.14, 0.20, 0.26, 0.32, 0.38, 0.44]
SX, SZ = [-0.526, -0.530, -0.540, -0.551, -0.562, -0.579, -0.596, -0.612, -0.628, -0.644, -0.656, -0.664], [0.650, 0.637, 0.607, 0.563, 0.517, 0.468, 0.419, 0.367, 0.316, 0.268, 0.236, 0.226]
WY = [-0.18, -0.10, -0.04, 0.024, 0.074, 0.124, 0.174, 0.224, 0.274, 0.324, 0.374, 0.424]
WX, WZ = [-0.476, -0.494, -0.512, -0.532, -0.548, -0.562, -0.576, -0.590, -0.603, -0.617, -0.630, -0.644], [0.668, 0.648, 0.618, 0.572, 0.529, 0.487, 0.446, 0.405, 0.365, 0.324, 0.283, 0.242]


def post():
    rows = []
    for y in np.arange(0.425, -0.180, -0.0425):
        gx, gz = float(np.interp(y, WY, WX)), float(np.interp(y, WY, WZ))
        sx, sz = float(np.interp(y, SY, SX)), float(np.interp(y, SY, SZ))
        inn = gx + 0.024
        g = car.shell.glass_over(inn, y, 0.1)
        g = gz + 0.014 if g is None else g
        q = float(smooth((-0.085 - y) / 0.045))                                # its top dives under the roof's lining
        rows.append([(inn - 0.010 * q, y, g - 0.0045 + 0.030 * q), (inn - 0.001 - 0.012 * q, y, g - 0.0200 + 0.034 * q), (sx + 0.034 - 0.022 * q, y, sz - 0.002 + 0.024 * q), (sx + 0.010 - 0.012 * q, y, sz - 0.014 + 0.018 * q), (sx + 0.003 - 0.007 * q, y, sz - 0.010 + 0.014 * q)])
    return pillar(rows, "C_Pillar", [np.array(r[4]) + (-0.001, 0, 0) for r in rows if r[4][2] > 0.262])


def roof():
    s, g = lining(car, 0.500, (-0.780, -0.050), 0.45, 0.013, "C_Lining")
    car.add("Cabin_Roof", g, 0.035)
    hx, hy, hz = [0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.54], [0.013, 0.009, 0.001, -0.009, -0.024, -0.039, -0.046], [0.658, 0.656, 0.654, 0.651, 0.646, 0.635, 0.622]
    rows = []
    for x in np.linspace(-0.530, 0.530, 23):
        y, z = float(np.interp(abs(x), hx, hy)), float(np.interp(abs(x), hx, hz))
        e = 0.055 * float(smooth((abs(x) - 0.40) / 0.11))
        def under(yy, zz):                                          # never through the roof
            h = car.shell.ray(np.array([x, yy, 0.45]), np.array([0, 0, 1.0]), "all")
            return min(zz, h[1][2] - 0.005) if h is not None else zz
        rows.append([(x, y + 0.028, z - 0.026), (x, y + 0.022, z - 0.036), (x, y - 0.022, under(y - 0.022, z - 0.018 + 0.5 * e)), (x, y - 0.076, under(y - 0.076, z + 0.004 + e)), (x, y - 0.096, under(y - 0.096, z + 0.045 + e))])
    h = loft(rows, [0, 0.006, 0.030, 0.012, 0], 0.012, (0, -0.4, 0.2)).lifted(wave(0.0006, 0.2, 62))
    car.add("Cabin_Roof", panel(h, h.whole(0.001, 0.003), (), 0.0015, 0.004, 0.016, mat="C_Lining"))
    for s_ in (-1, 1):
        rows = []
        for y in np.linspace(-0.118, -0.780, 15):                 # it begins above and behind the picture's corner
            x, z = float(np.interp(y, [-0.78, -0.40, -0.22, -0.16, -0.10, -0.04, 0.0], [-0.527, -0.527, -0.526, -0.530, -0.540, -0.551, -0.558])), float(np.interp(y, [-0.78, -0.40, -0.22, -0.16, -0.10, -0.04, 0.0], [0.661, 0.659, 0.650, 0.637, 0.607, 0.563, 0.532]))
            up_ = float(np.interp(y, [-0.12, -0.04], [0.036, 0.028]))
            rows.append([(s_ * (x + 0.075), y, z + up_ + 0.004), (s_ * (x + 0.036), y, z + up_ * 0.45), (s_ * (x + 0.010), y, z - 0.014), (s_ * (x + 0.003), y, z - 0.010)])
        r = loft(rows, [0, 0.020, 0.005, 0], 0.012, (0, -0.3, 0.2)).lifted(wave(0.0005, 0.2, 63))
        car.add("Cabin_Roof", panel(r, r.whole(0.001, 0.003), (), 0.0015, 0.004, 0.016, mat="C_Lining"))
        car.add("Cabin_Roof", seal(np.array([q[3] for q in rows]) + (s_ * 0.001, 0, 0), (-s_ * 0.55, 0, -0.8), 0.0060, 0.008))
        # The B-post, from the sill to the roof.
        def before_pane(x, y, z):                                 # its rear edge came through the quarter window's glass
            h = car.shell.ray((1.0, y, z), (-1.0, 0, 0), "glass", True)
            return min(x, h[1][0] - 0.004) if h is not None else x
        b = loft([[(s_ * q, y, z) for q, y in ((0.655 - k, -0.735), (0.628 - k, -0.745), (0.628 - k, -0.800), (before_pane(0.655 - k, -0.830, z), -0.830))]
                  for z, k in ((-0.32, 0.0), (0.0, 0.0), (0.23, 0.008), (0.45, 0.052), (0.50, 0.066), (0.55, 0.080), (0.60, 0.093), (0.66, 0.110))], [0, 0.012, 0.012, 0], 0.02, (0, -0.3, 0.2)).lifted(wave(0.0006, 0.2, 64))
        car.add("Cabin_Roof", facing(b.sheet(0.02, "C_Pillar"), (-s_, 0, 0)))
    for s_ in (-1, 1):                                       # the visors, folded up
        visor_under(car, "Cabin_Roof", s_ * 0.106, s_ * 0.408, -0.186, -0.042, 0.016, seed=45 + s_)


NEARER = 0.045
OUTER = ((-1, (-0.930, 0.110, 0.200), (-0.7601, 0.270, 0.340), 0.0, 0.0), (1, (0.7601, 0.110, 0.200), (0.930, 0.275, 0.340), 0.0045, 0.0045))      # side, the old housing's box, how far the right one stands ahead and up


def outer_mirrors():
    """The GTI's black housings, each on a ribbed rubber gaiter nearly as tall as itself. In the old model both wore the body's paint, and the gaiter was three fat rings."""
    from car_mirrors import AREA, FLAT, patches
    was, made = Old(car, low=(-1.0, 0.05, 0.15), high=(1.0, 0.36, 0.40)), []
    for s_, low, high, ahead, up in OUTER:
        g = was.part(*was.find(low=np.array(low) - 0.006, high=np.array(high) + 0.006), mat="C_Shell")
        P = to_gltf(g.P[g.T])
        n = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0])
        area = np.linalg.norm(n, axis=1) / 2
        n = n / np.maximum(2 * area, 1e-12)[:, None]
        n = n * np.where(n[:, 2] < 0, -1.0, 1.0)[:, None]
        # The glass, by car_mirrors.find's own rule, keeps a name it knows: the pane of the road behind is laid over it.
        at = np.flatnonzero((n[:, 2] > 0.7) & (area > 0))
        label = patches(P[at])
        piece = max((at[label == k] for k in np.unique(label)), key=lambda q: area[q].sum())
        whole = unit((n[piece] * area[piece, None]).sum(0))
        piece = piece[n[piece] @ whole > FLAT]
        log(f"outer mirror {'LR'[s_ > 0]}: {len(g.T)} triangles, its glass {area[piece].sum() * 1e4:.0f} cm2 (car_mirrors.py wants {AREA[0] * 1e4:.0f} to {AREA[1] * 1e4:.0f})")
        glass = np.isin(np.arange(len(g.T)), piece)
        # The old model's housings stand 4.5 cm too far out: from the seat one saw their necks and next to nothing of the glass.
        made += [q.move(-s_ * NEARER) for q in (smooth_box(pick(g, ~glass)), pick(g, glass).of("GLP_WingGlass").aged(0, 0))]
        # The gaiter: rings from inside the housing's flank to a little behind the black triangle on the door, whose slope the last ones take.
        a, b = np.array([-0.7760 + NEARER, 0.2100 + ahead, 0.2650 + up]), np.array([-0.6660, 0.2560 + ahead, 0.2655 + up])
        w = np.linspace(0, 2 * math.pi, 72, endpoint=False)
        t = np.unique(np.r_[np.linspace(0, 0.13, 5), np.linspace(0.13, 0.80, 109), np.linspace(0.80, 1.0, 9)])
        fold = np.where((t > 0.13) & (t < 0.80), 0.5 - 0.5 * np.cos((t - 0.13) / 0.67 * 5 * 2 * math.pi), 0.0) ** 1.5
        rows = []
        for q, f in zip(t, fold):
            wide, tall = 0.0400 + 0.0040 * q + 0.0030 * f, 0.0435 + 0.0015 * q + 0.0030 * f
            c, e = np.cos(w), np.sin(w)
            y, z = wide * np.sign(c) * np.abs(c) ** 0.80, tall * np.sign(e) * np.abs(e) ** 0.80
            lean = 0.51 * float(smooth((q - 0.35) / 0.65))
            rows.append((a + (b - a) * q) + np.stack([lean * z, y, z], 1))
        tube_ = strip(np.array(rows), closed=True, mat="C_Gaiter")
        out = tube_.P[tube_.T].mean(1)
        out = out - (a + (b - a) * np.clip((out[:, :1] - a[0]) / (b[0] - a[0]), 0, 1))
        N = np.cross(tube_.P[tube_.T[:, 1]] - tube_.P[tube_.T[:, 0]], tube_.P[tube_.T[:, 2]] - tube_.P[tube_.T[:, 0]])
        tube_ = tube_ if (N * out).sum() > 0 else tube_.flip()
        made.append(tube_ if s_ < 0 else tube_.mirror(0).shift_uv(0.071, 0.053))
    car.add("Body_Mirror", Geo.join(made), 0.02)


def rear_mirror():
    at = np.array([0.020, 0.100, 0.5540])
    M = frame(at, unit(car.eye - at) * 0.90 + unit((0, -1, 0.02)))
    foot = np.array([0.004, 0.166, 0])
    foot[2] = car.shell.glass_over(foot[0], foot[1]) - 0.0005
    q = into(M, foot + (0, -0.006, -0.012))
    shape = rounded([(-0.107, -0.024), (0.107, -0.024), (0.111, 0.026), (-0.111, 0.026)], 0.010, True, 7)
    body, glass = mirror(evenly(shape, 0.004, True), 0.026, 0.0032, 0.0016, [(0.0, 0.004, -0.022), (0.0, 0.010, -0.034), tuple(q)], 0.0055, 0.0100, 0.0120, mat="C_Small")
    lever = plate(box2(0.012, 0.020, 0.004), 0.0050, 0.0015, mat="C_Small").at(shifted(M, 0.0, -0.0300, -0.010, nod=10))
    car.add("Cabin_Mirror", body.at(M) + lever, 0.01)
    car.glass(shifted(M, z=0.0002), glass)


def floor():
    z = -0.325
    for s_ in (-1, 1):
        prof = [(-0.80, z), (0.30, z), (0.44, z + 0.045), (0.560, z + 0.220), (0.585, 0.02)]
        w = loft([[(s_ * a, y, zz) for y, zz in prof] for a in (0.09, 0.28, 0.46, 0.62)], [0, 0.05, 0.05, 0.03, 0], 0.03, (s_ * 0.35, -1.0, 1.5)).lifted(wave(0.0025, 0.16, 81))
        car.add("Cabin_Floor", w.sheet(0.022, "C_Carpet"))
        o = w.drop([(s_ * a, y, 0.2) for a, y in ((0.150, 0.400), (0.150, -0.100), (0.560, -0.100), (0.580, 0.340), (0.500, 0.400))], (0, 0, -1))
        o = rounded(o if area2(o) > 0 else o[::-1], 0.035, True, 7)
        car.add("Cabin_Floor", panel(w.lifted(wave(0.0020, 0.14, 82), Lift(lambda uv: np.full(len(uv), 0.0070))), o, (), 0.0030, 0.007, 0.022, mat="C_Mat"))
        sill = loft([[(s_ * 0.612, y, z - 0.004), (s_ * 0.628, y, z + 0.070), (s_ * 0.690, y, z + 0.082)] for y in (0.55, 0.2, -0.2, -0.80)], [0, 0.02, 0], 0.03, (0, -0.2, 1.0))
        car.add("Cabin_Floor", sill.sheet(0.022, "C_Carpet"))
    # Over the tunnel behind the console: there the old floor's bare paint was seen between the seats.
    hump = loft([[(x, y, z - 0.0015 + h) for x, h in ((-0.115, 0.0), (-0.060, 0.034), (0.060, 0.034), (0.115, 0.0))] for y in (-0.250, -0.480, -0.720)], [0, 0.030, 0.030, 0], 0.03, ABOVE).lifted(wave(0.0018, 0.15, 84))
    car.add("Cabin_Floor", hump.sheet(0.022, "C_Carpet"))
    for x, w, h, y, zz in ((X - 0.095, 0.052, 0.050, 0.400, -0.180), (X + 0.010, 0.056, 0.050, 0.400, -0.180), (X + 0.100, 0.042, 0.090, 0.420, -0.200)):
        ribs = [groove(np.array([(-w * 0.42, b), (w * 0.42, b)]), 0.0015, 0.0012) for b in np.arange(-h / 2 + 0.010, h / 2 - 0.006, 0.0085)]
        car.add("Cabin_Floor", panel(Plane(np.eye(4), ribs), box2(w, h, 0.007, 5), (), 0.0020, 0.008, 0.006, mat="C_Rubber").at(frame((x, y, zz), (0, -0.80, 0.60))) + pipe(np.array([(x, y + 0.006, zz), (x, y + 0.055, zz + 0.10), (x, y + 0.075, zz + 0.20)]), 0.006, 12, mat="C_Small"))


def rear():
    """The bench behind, seen past the seats and through the windows."""
    b = loft([[(x, -0.700, -0.300), (x, -0.690, -0.150), (x, -1.060, -0.170), (x, -1.200, 0.250), (x, -1.270, 0.252)] for x in (-0.610, -0.3, 0.0, 0.3, 0.610)], [0, 0.045, 0.05, 0.03, 0], 0.03, ABOVE)
    cuts = [np.array([b.find((x, -0.70, -0.16)), b.find((x, -1.19, 0.24))]) for x in (-0.33, 0.0, 0.33)]
    b = b.lifted(wave(0.003, 0.25, 83), *[groove(c, 0.004, 0.009) for c in cuts])
    car.add("Cabin_Floor", b.sheet(0.022, "C_ClothDark"))
    # Beside it, from the post to the backrest and up to the quarter window's sill: vinyl as on the doors, where the wings' painted insides were seen.
    ends = lambda z: float(np.interp(z, (-0.30, 0.23), (-1.110, -1.245)))
    for s_ in (-1, 1):
        card = loft([[(s_ * x, -0.810 + (ends(z) + 0.810) * t, z) for x, z in ((0.700, 0.2305), (0.660, 0.2305), (0.654, 0.212), (0.652, 0.0), (0.648, -0.325))] for t in (0.0, 0.25, 0.5, 0.75, 1.0)], [0, 0.004, 0.012, 0, 0], 0.02, (0, -0.95, 0.1)).lifted(wave(0.0007, 0.18, 85))
        car.add("Cabin_Floor", facing(card.sheet(0.026, "C_Card"), (-s_, 0, 0.2)))


car.material("C_Blue", "plain", (0.05, 0.22, 0.55), rough=0.6)
car.material("C_Shell", "plastic_fine", 0.032, rough=1.12, bump=0.7)
car.material("C_Gaiter", "rubber", 0.028, rough=1.15, specular=0.20)
car.looks["GLP_WingGlass"] = {"albedo": np.array([0.80, 0.81, 0.82]), "rough": 0.03, "metal": 1.0, "extras": {"surface": "plain"}}      # car_mirrors.py finds the outer mirrors' glass by this name
for s_, low_, high_, ahead_, up_ in OUTER:
    car.drop(material="^GLP_(Paint|Lining)$", low=low_, high=high_)
    car.drop(material="^GLP_Paint$", low=(min(s_ * 0.780, s_ * 0.660), 0.160, 0.210), high=(max(s_ * 0.780, s_ * 0.660), 0.300, 0.320))
    car.rules[-1]["triangles"] = 9600                                      # the old gaiter alone, not the door under it
dash()
hood_, deep_ = hood(opening(), L, shifted(F, z=0.004), lip=(0.0135, 0.0150, 0.0120), mid=((0.0125, 0.110, -0.004), (0.021, 0.050, 0.0), (0.0140, 0.012, 0.0)), far=((0.004, 0.200, -0.088), (0.022, 0.125, -0.010), (0.0100, 0.030, -0.010)),
                    radii=(0, 0.0035, 0.0100, 0.030, 0), shrink=(0.985, 0.94), outer="C_Module", seed=3)
car.add("Cabin_Dash", hood_)
module()
instruments(deep_)
column()
car.steering(W, wheel())
post_ = post()
car.add("Cabin_Roof", post_ + post_.mirror(0), 0.015)
rear_mirror()
outer_mirrors()
if "stage1" not in sys.argv:
    stack()
    left = door()
    car.add("Cabin_Door_L", left, 0.02)
    car.add("Cabin_Door_R", left.mirror(0), 0.02)
    roof()
    for s_ in (-1, 1):
        stripes = [(0.0, 0.47, "C_ClothDark"), (0.47, 0.53, "C_Red"), (0.53, 1.0, "C_ClothLight")]
        car.add("Cabin_Seats", seat(car, s_ * 0.360, 17, "C_ClothDark", "C_Leather", "C_Hard", foot=(-0.395, -0.150), height=0.57, stripes=stripes, head_at=0.645, base=-0.320), 0.03)
    floor()
    rear()
car.sees({"speed": (shifted(F, *SPEED_AT), 0.046), "revs": (shifted(F, *REVS_AT), 0.046), "oil": (shifted(F, *OIL_AT), 0.026), "fuel": (shifted(F, *FUEL_AT), 0.026), "oil temp": (shifted(F, *TEMP_AT), 0.026), "water": (shifted(F, *WATER_AT), 0.026)})
if "slice" in sys.argv:
    car.slice(x=X, name="new", low=(-0.75, -0.45), high=(0.95, 0.75))
    car.slice(x=0.03, name="new_middle", low=(-0.75, -0.45), high=(0.95, 0.75))
    car.slice(y=0.10, name="new_doors", low=(-0.95, -0.45), high=(0.95, 0.75))
    car.slice(z=0.18, name="new_plan", low=(-0.95, -0.8), high=(0.95, 0.9))
sizes(car, Dash=0.016, Console=0.020, Door_L=0.025, Door_R=0.025, Seats=0.034, Roof=0.032, Floor=0.040)
tuck(car, but=[((-0.70, 0.36, 0.20), (0.70, 0.80, 0.62))])                  # not what meets the glass at its foot (the wipers, which lay here, are car_wipers.py's)
car.finish(occlusion=not QUICK, to=TO)
