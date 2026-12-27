"""The v8's cabin (McLaren 570S, 2015-20), from photographs: a swept dashboard in black Alcantara over a light grey lower one, the single display in its hooded frame, the portrait screen on a
floating console under two round vents, end vents in grey pods, a wheel with carbon spokes and nothing on it.

blender --background --factory-startup --python cabin_v8.py [-- quick] [only=dash,wheel]     (quick: no occlusion)"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cabin_coupe import *  # noqa: E402,F403
from cabin_tuck import behind_glass, clear_of_arch, tuck  # noqa: E402

QUICK = "quick" in sys.argv
car = start("v8")
car.drop(node=r"^Object_(14|16|8|6|10|4|12)$")

car.material("C_Suede", "alcantara", 0.024, fuzz=0.15)                          # nearly black; more nap than this stands pale at the flat angle the lid is seen at
car.material("C_Nap", "alcantara", 0.080, fuzz=0.55)                            # the roof's and the pillars': the same charcoal in the photographs, but in the dash's 0.031 they were a black hole over the picture
car.material("C_Hide", "leather_fine", 0.031, rough=1.05)
car.material("C_Grey", "leather_fine", (0.330, 0.325, 0.312))
car.material("C_Wheel", "leather_wheel", 0.030)
car.material("C_Spoke", "carbon", 0.62, rough=0.85)
car.material("C_Thread", "thread", (0.36, 0.355, 0.34))
car.material("C_Satin", "metal_satin", 0.050, rough=1.25, metal=0)           # the display's frame: dark grey satin paint
car.material("C_Silver", "metal_satin", (0.55, 0.56, 0.58), rough=0.95)
car.material("C_Vent", "plastic_fine", 0.030, rough=0.95, bump=0.35)
car.material("C_Plastic", "plastic_fine", 0.034, rough=1.05, bump=0.6)
car.material("C_Gloss", "gloss_black", 0.030)
car.material("C_Frit", "gloss_black", 0.030, rough=1.6)
car.material("C_Trim", "plastic_fine", 0.030, rough=1.2, bump=0.5)
car.material("C_Needle", "plain", (0.85, 0.20, 0.02), rough=0.5, lit=(0.9, 0.25, 0.03))
car.material("C_Red", "gloss_black", (0.42, 0.012, 0.010))
car.material("C_Carpet", "carpet", 0.034)
car.material("C_Belt", "cloth_a", 0.034)
car.material("C_White", "plain", (0.80, 0.80, 0.80), rough=0.5, lit=0.9)

def add(node, geo, size=0.015, angle=42.0, put=car.add):
    """The library's add() keeps the smallest `size` named for a node; nothing here needs finer pieces than 22 mm for its occlusion."""
    return put(node, geo, max(size, 0.022), angle)


car.add = add
car.seat(eye=(-0.3577, 0.0380, 0.3160))                                       # 2.4 cm forward, 3.9 cm lower than in the old model: the windscreen's upper edge then stands where a driver sees it
X = -0.358                                                                    # the driver's middle
tilt = lambda deg: (0, -math.cos(math.radians(deg)), math.sin(math.radians(deg)))
W = frame((X, 0.495, 0.077), tilt(20))                                        # the wheel's hub
F = frame((X, 0.750, 0.100), tilt(17))                                        # the display
S = frame((0.0, 0.688, -0.018), tilt(27))                                     # the screen's console
EDGE = Frame(car, (1.05, 1.02, 1.00, 0.97, 0.94, 0.90, 0.85, 0.80, 0.75, 0.70, 0.65, 0.60, 0.55, 0.50, 0.46, 0.43, 0.40, 0.35, 0.30, 0.20, 0.10, 0.0, -0.10, -0.20))


# --- the steering wheel: 352 mm, flat at the bottom, black leather, spokes of carbon ------------------------------------------------------------------------------------------
def wheel():
    flat = 0.152
    stubs = [Stub(2.0, 0.126, 0.0400, 0.0125, 0.016, -0.0040), Stub(178.0, 0.126, 0.0400, 0.0125, 0.016, -0.0040), Stub(270.0, 0.110, 0.0720, 0.0125, 0.012, -0.0040)]
    leather, _ = rim(0.176, 0.0162, 0.0148, stubs, bulges=[(28, 0.0022, 13), (152, 0.0022, 13)], flat=flat, voxel=0.0025, seam=52.0, thread=0.00075, pitch=0.0050, seed=3)
    side = lambda s: rounded([(0.030 * s, 0.036), (0.083 * s, 0.0285), (0.130 * s, 0.0215), (0.130 * s, -0.0130), (0.086 * s, -0.0225), (0.030 * s, -0.050)], [0.004, 0.03, 0.004, 0.004, 0.03, 0.004])
    gap = lambda s: rounded([(0.050 * s, 0.0215), (0.084 * s, 0.0185), (0.1185 * s, 0.0125), (0.1185 * s, -0.0045), (0.088 * s, -0.0110), (0.050 * s, -0.0240)], [0.005, 0.03, 0.006, 0.006, 0.03, 0.005])
    turnd = lambda o: o if area2(o) > 0 else o[::-1]
    low = rounded([(-0.047, -0.030), (-0.0355, -0.080), (-0.0330, -0.118), (0.0330, -0.118), (0.0355, -0.080), (0.047, -0.030)], [0.004, 0.03, 0.004, 0.004, 0.03, 0.004])
    lowgap = rounded([(-0.030, -0.045), (-0.0235, -0.080), (-0.0195, -0.1035), (0.0195, -0.1035), (0.0235, -0.080), (0.030, -0.045)], [0.004, 0.03, 0.007, 0.007, 0.03, 0.004])
    z0, z1, e = -0.0125, 0.0015, 0.0042
    solid = slab(turnd(side(1)), z0, z1, e).cut(slab(turnd(gap(1)), -0.05, 0.05, 0.0002), 0.0016) | slab(turnd(side(-1)), z0, z1, e).cut(slab(turnd(gap(-1)), -0.05, 0.05, 0.0002), 0.0016)
    solid = solid.melt(slab(turnd(low), z0, z1, e).cut(slab(turnd(lowgap), -0.05, 0.05, 0.0002), 0.0016), 0.004)
    carbon = solid.mesh(0.0019, "C_Spoke")
    def dish(P):                                                              # towards the hub the spokes fall away from the driver
        k = np.clip((np.hypot(P[:, 0], P[:, 1]) - 0.045) / 0.075, 0, 1)
        return P + np.stack([0 * k, 0 * k, -0.0010 - 0.0075 * (1 - k * k * (3 - 2 * k))], 1)
    carbon = carbon.map(dish)
    hz = 0.0
    pad_ = lathe(bent([(0.0560, -0.030), (0.0622, -0.010), (0.0612, 0.0080), (0.0500, 0.0170), (0.0478, 0.0156), (0.0456, 0.0176), (0.0300, 0.0185), (0.0222, 0.0172), (0.0216, 0.0150)],
                      [0, 0.010, 0.0070, 0.0022, 0.0009, 0.0022, 0.03, 0.0012, 0], 7), 108, mat="C_Hide")
    badge = Picture(car, "badge", 0.0440, 0.0440, 1024, "#b9bcc0", 0.22)
    badge.disc(0, 0, 0.0208, "#17181a").disc(0, 0, 0.0196, "#1d1e21")
    swoosh = np.vstack([spline([(-0.0125, -0.0006), (-0.0075, 0.0052), (0.0010, 0.0072), (0.0128, 0.0068)], 0.0008), spline([(0.0128, 0.0068), (0.0088, 0.0022), (0.0072, -0.0042), (0.0060, -0.0072)], 0.0008)[1:],
                        spline([(0.0060, -0.0072), (0.0036, -0.0008), (-0.0028, 0.0018), (-0.0125, -0.0006)], 0.0008)[1:-1]])
    badge.shape(swoosh, "#c9ccd0")
    badge.done()
    disc = badge.face(circle(0.0215, 96)).split(0.004).map(lambda P: P + np.stack([0 * P[:, 0], 0 * P[:, 0], 0.0158 + 0.0012 * (1 - (np.hypot(P[:, 0], P[:, 1]) / 0.0215) ** 2)], 1))
    back = lathe(bent([(0.0480, -0.070), (0.0500, -0.030), (0.0560, -0.0285)], [0, 0.003, 0], 4), 72, mat="C_Plastic")
    # The shift paddles: one rocker behind the wheel, a blade on either side.
    blade = rounded([(0.050, -0.012), (0.078, -0.026), (0.104, -0.030), (0.1235, -0.010), (0.1290, 0.026), (0.1200, 0.0600), (0.1050, 0.0660), (0.0980, 0.040), (0.0800, 0.016), (0.050, 0.010)], [0.004, 0.02, 0.012, 0.02, 0.05, 0.010, 0.008, 0.03, 0.02, 0.004])
    paddle = plate(blade, 0.0045, 0.0012, step=0.006, mat="C_Satin").split(0.008).map(lambda P: P + np.stack([0 * P[:, 0], 0 * P[:, 0], -0.0360 + 0.09 * np.clip(P[:, 0] - 0.085, 0, 1) - 1.8 * np.clip(P[:, 0] - 0.108, 0, 1) ** 2], 1))
    paddles = paddle + paddle.mirror(0).shift_uv(0.11, 0.05)
    leather.UV[:] *= 1.45                                                     # the wheel's hide is finer than the tile's
    pad_.UV[:] *= 1.7
    at = np.degrees(np.arctan2(leather.P[leather.T].mean(1)[:, 1], leather.P[leather.T].mean(1)[:, 0]))
    loose = (leather.M == list(leather.names).index("C_Thread")) & ((np.abs(at - 2) < 16) | (np.abs(at) > 162))
    leather = Geo(leather.P, leather.T[~loose], leather.UV, C=leather.C, A=leather.A, M=leather.M[~loose], names=leather.names)
    hands = leather
    for a in (22, 158):
        hands = hands.worn((0.160 * math.cos(math.radians(a)), 0.160 * math.sin(math.radians(a)), 0.010), 0.045, 1.2)
    return hands + carbon + pad_ + disc + back + paddles


# --- the dashboard's skin ---------------------------------------------------------------------------------------------------------------------------------------------------
KX = (-0.772, -0.62, -0.50, -0.36, -0.20, -0.08, 0.0, 0.08, 0.18, 0.30, 0.50, 0.62, 0.772)
SHAPE = {"By": (0.900, 0.920, 0.930, 0.950, 0.950, 0.945, 0.945, 0.945, 0.940, 0.935, 0.930, 0.920, 0.900), "Bz": (0.140, 0.146, 0.149, 0.149, 0.151, 0.155, 0.156, 0.155, 0.154, 0.152, 0.149, 0.146, 0.140),
         "Cy": (0.765, 0.752, 0.768, 0.800, 0.785, 0.790, 0.792, 0.785, 0.752, 0.733, 0.735, 0.747, 0.762), "Cz": (0.120, 0.124, 0.129, 0.131, 0.136, 0.139, 0.140, 0.140, 0.137, 0.133, 0.129, 0.124, 0.120),
         "Dy": (0.742, 0.728, 0.732, 0.742, 0.745, 0.765, 0.768, 0.760, 0.726, 0.708, 0.712, 0.724, 0.738), "Dz": (0.000, 0.000, 0.000, 0.006, 0.002, 0.000, 0.000, 0.000, -0.005, -0.008, -0.006, 0.000, 0.000),
         "Ey": (0.790, 0.785, 0.785, 0.790, 0.795, 0.800, 0.800, 0.795, 0.785, 0.780, 0.780, 0.785, 0.790), "Ez": (-0.070,) * 13}
BASE = np.array([(0.0, 1.408, 0.111), (0.157, 1.395, 0.112), (0.308, 1.361, 0.113), (0.446, 1.314, 0.116), (0.57, 1.250, 0.121), (0.65, 1.195, 0.126), (0.71, 1.150, 0.131), (0.749, 1.050, 0.155), (0.80, 0.985, 0.165)])


def base(x):
    """The windscreen's lower edge at x: (y, z)."""
    return float(np.interp(abs(x), BASE[:, 0], BASE[:, 1])), float(np.interp(abs(x), BASE[:, 0], BASE[:, 2]))


def dash_skin():
    cage = []
    for x in KX:
        v = {k: float(np.interp(x, KX, a)) for k, a in SHAPE.items()}
        yb, zb = base(x)
        yb, zb = min(yb, 1.30 if abs(x) > 0.7 else 9) - 0.001, zb - 0.004
        if abs(x) > 0.75:
            yb, zb = 1.000, 0.128
        cage.append([(x, v["Ey"], v["Ez"]), (x, v["Dy"], v["Dz"]), (x, v["Cy"], v["Cz"]), (x, v["By"], v["Bz"]), (x, yb, zb)])
    return loft(cage, [0, 0.060, 0.080, 0.70, 0], 0.012, ABOVE, 7)


SKIN = dash_skin()
POD_VENT = 0.646                                                              # how far out the end vents stand


def pod_line(s):
    """The seam between the grey pod round the end vent and the black dashboard: from the lower edge up and out to the car's side."""
    return [(s * 0.548, 0.785, -0.068), (s * 0.536, 0.735, 0.000), (s * 0.545, 0.745, 0.060), (s * 0.578, 0.775, 0.112), (s * 0.630, 0.830, 0.139), (s * 0.700, 0.890, 0.144), (s * 0.768, 0.910, 0.141)]


def dash():
    k = 0.0006                                                                # half a gap
    top = SKIN.V - 0.105
    left, right = on(SKIN, pod_line(-1)), on(SKIN, pod_line(1))
    lo, U = 0.003, SKIN.U
    main_l, main_r = beside(left, k), beside(right, -k)
    main_l, main_r = main_l[main_l[:, 0] > 0.004], main_r[main_r[:, 0] < U - 0.004]
    main = region([(main_l[0][0], lo), (main_r[0][0], lo)], main_r[1:], [(U - 0.003, main_r[-1][1]), (U - 0.003, top - k)], [(0.003, top - k), (0.003, main_l[-1][1])], main_l[::-1][:-1])
    # Double seams either side of the display, a single one round the passenger's pad.
    seams = [on(SKIN, [(X + s * 0.190, 1.18, 0.135), (X + s * 0.194, 0.960, 0.150), (X + s * 0.198, 0.80, 0.130), (X + s * 0.204, 0.745, 0.050), (X + s * 0.212, 0.742, 0.000), (X + s * 0.222, 0.785, -0.066)]) for s in (-1, 1)]
    pad_seam = on(SKIN, [(0.300, 1.10, 0.140), (0.272, 0.950, 0.153), (0.236, 0.790, 0.143), (0.200, 0.730, 0.080), (0.172, 0.725, 0.010), (0.155, 0.775, -0.062)])
    low, high = 0.0050, top - 0.0035
    keep = lambda c: c[(c[:, 1] > low) & (c[:, 1] < high)]
    seams, pad_seam = [keep(c) for c in seams], keep(pad_seam)
    suede = SKIN.lifted(pad(main, 0.0016, 0.012), wave(0.0006, 0.17, 1), *[groove(c, 0.0017, 0.0026) for c in seams + [pad_seam]])
    slot = box2(0.030, 0.0080, 0.0039)
    at = SKIN.find((0.262, 0.715, 0.018))
    badge = Fitting(lathe([(0.0, 0.0)] * 2, 4) if False else panel(Plane(frame((0, 0, 0.0012), (0, 0, 1), (0, 1, 0))), box2(0.032, 0.0100, 0.0049), [Hole(box2(0.0270, 0.0052, 0.0025), 0.0020, 0.0005, "C_Gloss")], 0.0008, 0.004, 0.006, mat="C_Silver"), Hole(slot, 0.004, 0.0006))
    holes, things = fit(suede, [(badge, at[0], at[1])])
    k1, k2 = knob_light(), knob_mirror()
    more, more_things = fit(suede, [(k1, *SKIN.find((X - 0.142, 0.742, -0.012))), (k2, *SKIN.find((X + 0.142, 0.742, -0.012)))])
    # Behind the console's two vents the skin is cut out, or it would stand in their ducts.
    ducts = []
    for x in (-0.0385, 0.0385):
        ring = Plane(S).at(circle(0.0290, 40, x, 0.1235))
        way = np.array([SKIN.hit(p, p - S[:3, 2] * 0.2) for p in ring])
        ducts.append(Hole(way if area2(way) > 0 else way[::-1], 0.002, 0.0004))
    skin_ = panel(suede, main, holes + more + ducts, 0.0022, 0.012, 0.016, mat="C_Suede")
    car.add("Cabin_Dash", skin_ + things + more_things, 0.017)
    for i, c in enumerate(seams + [pad_seam]):
        car.add("Cabin_Dash", sewn(skin_, suede, c, 0.0050, 0.0036, 0.00062, 0.0085, seed=i))
    # The pods.
    for s, line in ((-1, left), (1, right)):
        edge = beside(line, -k if s < 0 else k)
        edge = edge[(edge[:, 0] > 0.004) & (edge[:, 0] < U - 0.004)]
        end = 0.003 if s < 0 else U - 0.003
        o = region([(end, lo), (edge[0][0], lo)], edge[1:], [(end, edge[-1][1])])
        seam = beside(line, 0.0075 * s)
        seam = seam[(seam[:, 0] > 0.012) & (seam[:, 0] < U - 0.012) & (seam[:, 1] > 0.010)]
        hide = SKIN.lifted(pad(o, 0.0026, 0.012), wave(0.0005, 0.12, 11 + s))
        where = SKIN.find((s * POD_VENT, 0.735, 0.058))
        holes, things = fit(hide, [(eye_vent(0.0365, spin=9 * s), *where)])
        pod = panel(hide, o, holes, 0.0022, 0.012, 0.010, mat="C_Grey")
        car.add("Cabin_Dash", pod + things + sewn(pod, hide, seam, 0.0050, 0.0036, 0.00062, seed=20 + s), 0.014)
    # The demister's strip under the windscreen, a long slot in it.
    strip_ = rect(0.003, top + k, U - 0.003, SKIN.V - 0.002, 0.004)
    slots = [Hole(rect(a, top + 0.034, b, top + 0.046, 0.004), 0.014, 0.0010, "C_Dark") for a, b in ((U * 0.10, U * 0.36), (U * 0.375, U * 0.625), (U * 0.64, U * 0.90))]
    car.add("Cabin_Dash", panel(SKIN.lifted(wave(0.0004, 0.2, 5)), strip_, slots, 0.0015, 0.010, 0.012, mat="C_Trim"), 0.02)


def knob_light():
    """The light switch: a black collar with its marks, a knob with a bright teardrop round it."""
    collar = lathe(bent([(0.0225, -0.002), (0.0225, 0.0030), (0.0205, 0.0046), (0.0150, 0.0040), (0.0142, 0.0010)], [0, 0.0012, 0.0012, 0.0010, 0], 4), 72, mat="C_Gloss")
    drop_ = rounded([(0.0, 0.0165), (-0.0105, 0.0040), (-0.0100, -0.0090), (0.0, -0.0135), (0.0100, -0.0090), (0.0105, 0.0040)], [0.003, 0.008, 0.009, 0.010, 0.009, 0.008])
    inner = offset(drop_, -0.0017)
    ring = plate(drop_, 0.0085, 0.0007, [Hole(inner, 0.004, 0.0005)], 0.004, mat="C_Silver").move(0, 0, 0.0125)
    face = plate(offset(inner, -0.0003), 0.008, 0.0008, step=0.004, mat="C_Vent").move(0, 0, 0.0117)
    say = icon("lamp", 0.0034, "C_White").move(0, 0.0182, 0.0047) + text("0", 0.0026, "arial", "C_White").move(-0.0165, 0.0085, 0.0047) + text("1", 0.0026, "arial", "C_White").move(0.0165, 0.0085, 0.0047) + icon("fog", 0.0048, "C_White").move(0, -0.004, 0.01175)
    return Fitting(collar + ring + face + say, Hole(circle(0.0215, 56), 0.006, 0.0006))


def knob_mirror():
    """The mirrors' switch: the same collar, a round knob with a red line of light."""
    collar = lathe(bent([(0.0225, -0.002), (0.0225, 0.0030), (0.0205, 0.0046), (0.0150, 0.0040), (0.0142, 0.0010)], [0, 0.0012, 0.0012, 0.0010, 0], 4), 72, mat="C_Gloss")
    k = knob(0.0128, 0.0105, 0, taper=0.97, mark=None, mat="C_Vent").geo + lathe(bent([(0.0131, 0.0085), (0.0131, 0.0108), (0.0112, 0.0112)], 0.0005, 3), 64, mat="C_Silver")
    say = ribbon(circle(0.0100, 30, start=70, end=170), 0.0007, mat="C_Needle").move(0, 0, 0.0106) + text("P", 0.0036, "arialbd", "C_White").move(0, 0, 0.0106)
    say = say + icon("left", 0.0030, "C_White").move(-0.0150, 0.0100, 0.0046) + icon("right", 0.0030, "C_White").move(0.0150, 0.0100, 0.0046)
    return Fitting(collar + k + say, Hole(circle(0.0215, 56), 0.006, 0.0006))


# --- the display and its frame ------------------------------------------------------------------------------------------------------------------------------------------------
def opening():
    half = [(0.000, 0.0585), (0.045, 0.0570), (0.090, 0.0500), (0.130, 0.0345), (0.158, 0.0120), (0.1635, -0.0070), (0.156, -0.0300), (0.140, -0.0480), (0.118, -0.0570), (0.090, -0.0565), (0.062, -0.0480), (0.038, -0.0395), (0.018, -0.0360)]
    pts = half + [(0.0, -0.0352)] + [(-x, y) for x, y in half[:0:-1]]
    o = spline(np.array(pts), 0.005, True)
    return o[::-1] if area2(o) < 0 else o


def lip_depth(y):
    """How far the frame's lip stands before the display (its top leans to the driver)."""
    return 0.043 + 0.16 * y


def binnacle():
    o = opening()
    start_ = int(np.argmin(o[:, 1] + np.abs(o[:, 0]) * 3))
    o = np.roll(o, -start_, 0)
    n = outward(o)
    P3 = lambda q, d: F[:3, 3] + q[:, :1] * F[:3, 0] + q[:, 1:2] * F[:3, 1] + np.reshape(d, (-1, 1)) * F[:3, 2]
    d = lip_depth(o[:, 1])
    up, down = np.clip(n[:, 1], 0, 1) ** 2, np.clip(-n[:, 1], 0, 1) ** 2
    hump = np.exp(-(o[:, 0] / 0.045) ** 2) * (o[:, 1] < 0)
    wide = 0.0115 + 0.0010 * down + 0.0060 * hump
    deep = P3(o - n * 0.0012, np.full(len(o), 0.0006))
    lip_in = P3(o, d - 0.001)
    lip_out = P3(o + n * wide[:, None], d - 0.0015)
    side = P3(o + n * (wide + 0.0035)[:, None], d - 0.022)
    far = P3(o + n * (wide + 0.004)[:, None], d - 0.110 + 0.02 * down)
    skin = loft(np.stack([deep, lip_in, lip_out, side, far], 1), [0, 0.0038, 0.0052, 0.012, 0], 0.007, ABOVE, 6, closed=True)
    skin = skin.lifted(wave(0.0002, 0.09, 3, skin.U))
    v = skin.rows(1, 0.009)
    vin = skin.find(lip_in[len(o) // 3])[1]
    way = 1 if skin.find(far[len(o) // 3])[1] > vin else -1
    cut = v[np.argmin(np.abs(v - (vin - way * 0.010)))]
    a, b = (v[v <= cut], v[v >= cut]) if way > 0 else (v[v >= cut], v[v <= cut])
    u = skin.rows(0, 0.010)
    car.add("Cabin_Dash", skin.sheet(mat="C_Trim", u=u, v=a) + skin.sheet(mat="C_Satin", u=u, v=b), 0.012)
    car.add("Cabin_Dash", cluster(offset(o, 0.0004)).at(F))


def hood():
    """The leather visor over the display's frame: an arch from tip to tip, sharp at its ends, running out into the dashboard's top; a bright blade under either end."""
    xs = np.array([-0.206, -0.196, -0.178, -0.150, -0.110, -0.060, 0.0, 0.060, 0.110, 0.150, 0.178, 0.196, 0.206])
    zf = np.array([0.1240, 0.1290, 0.1380, 0.1530, 0.1680, 0.1785, 0.1820])
    yf = np.array([0.8050, 0.7850, 0.7520, 0.7200, 0.6970, 0.6840, 0.6800])
    zf, yf = np.r_[zf, zf[-2::-1]], np.r_[yf, yf[-2::-1]]
    th = np.array([0.0030, 0.0060, 0.0095, 0.0120, 0.0135, 0.0140, 0.0140])
    th = np.r_[th, th[-2::-1]]
    cage = []
    for x, z, y, t in zip(xs, zf, yf, th):
        ztop = float(np.interp(x, KX, SHAPE["Bz"]))
        cage.append([(X + x, y + 0.055, z - 0.0045), (X + x, y, z - 0.0005), (X + x, y + 0.004, z + t * 0.95), (X + x, y + 0.115, min(z + t + 0.0065, 0.1985)), (X + x * 1.03, 1.06, ztop - 0.012)])
    skin = loft(cage, [0, 0.0045, 0.0085, 0.16, 0], 0.009, ABOVE, 6)
    line = np.stack([np.linspace(0.022, skin.U - 0.022, 60), np.full(60, 0.0)], 1)
    # The seam lies 16 mm behind the front edge, over the arch.
    lip = np.array([skin.find((X + x, y + 0.020, z + t)) for x, z, y, t in zip(xs[1:-1], zf[1:-1], yf[1:-1], th[1:-1])])
    line = spline(lip, 0.008)
    o = rect(0.0010, 0.0010, skin.U - 0.0010, skin.V - 0.0010, 0.006)
    hide = skin.lifted(groove(line, 0.0010, 0.0016), wave(0.0005, 0.11, 8))
    g = panel(hide, o, (), 0.0012, 0.003, 0.009, mat="C_Suede")
    car.add("Cabin_Dash", g + sewn(g, hide, beside(line, 0.0040), 0.0050, 0.0036, 0.00062, seed=31), 0.013)
    for s in (-1, 1):
        k = np.array([1, 2, 3]) if s < 0 else np.array([-2, -3, -4])
        p = np.array([(X + xs[i], yf[i] + 0.0105, zf[i] - 0.0048) for i in k])
        p = np.vstack([p[0] + (p[0] - p[1]) * 0.35, p])
        car.add("Cabin_Dash", sweep(spline(p, 0.004), box2(0.011, 0.0034, 0.0012, 3), up=(0, -0.25, 1), scale=np.array([0.35, 1.0, 1.0, 0.5]), ends="round", round_end=0.001, mat="C_Silver"), 0.01)


REVS = lambda v: -142.0 + 26.0 * np.asarray(v, float)
RING = 0.0455
ORANGE, WHITE, DIM, RED, GREEN = "#ff8a1e", "#f2f4f6", "#9aa0a6", "#e2231c", "#1fd24a"


def arc_scale(low, high, a0, a1):
    return swing(low, high, a0, a1)


def cluster(outline):
    """The display behind its glass: a big rev counter with the speed and the gear in it, the journey on the left, temperatures and fuel on the right."""
    d = Picture(car, "cluster", 0.340, 0.130, 4096, "#030304", 0.16, 0.002)                                          # as black as the ground of the game's figures: a lighter one stood round them as boxes at night
    # The rev counter.
    d.arc(0, 0, 0.0365, REVS(0), REVS(9.35), 0.0145, "#15181c")
    d.arc(0, 0, 0.0303, REVS(0), REVS(9.35), 0.0022, "#22262b")
    d.arc(0, 0, RING, REVS(-0.45), REVS(8.5), 0.0010, "#dfe3e6").arc(0, 0, RING - 0.0010, REVS(8.5), REVS(9.35), 0.0026, RED)
    d.ticks(0, 0, RING - 0.0056, RING - 0.0010, REVS(np.arange(0, 10)), 0.00075, WHITE).ticks(0, 0, RING - 0.0033, RING - 0.0012, REVS(np.arange(0, 9.01, 0.25)), 0.00042, DIM)
    d.words("RPM", 0.0345, -0.0095, 0.0017, DIM, "bahnschrift", squeeze=1.2).words("x1000", 0.0345, -0.0121, 0.0012, "#6d7278", "bahnschrift", squeeze=1.2)
    d.words("km/h", 0.0112, -0.0112, 0.0025, WHITE, "bahnschrift", squeeze=1.25)
    d.line([(0.0365, -0.0302), (0.0815, -0.0302)], 0.00022, DIM)
    d.words("H NORMAL", 0.0500, -0.0338, 0.0020, WHITE, "bahnschrift", squeeze=1.2).words("P NORMAL", 0.0500, -0.0372, 0.0020, WHITE, "bahnschrift", squeeze=1.2)
    # Left: odometer, journey, trip; the car with its three green signs.
    for y, name, value in ((0.0205, "ODOMETER", None), (0.0055, "JOURNEY", "206.5"), (-0.0095, "TRIP", "84.2")):
        d.words(name, -0.1140 + 0.0011 * len(name), y, 0.0020, ORANGE, "bahnschrift", squeeze=1.25)
        d.words("km", -0.0865, y - 0.0064, 0.0014, WHITE, "bahnschrift", squeeze=1.2)
        if value:
            d.words(value, -0.0985, y - 0.0060, 0.0030, WHITE, "bahnschrift", squeeze=1.2)
    d.words("21\u00b0C", -0.1080, -0.0350, 0.0028, WHITE, "bahnschrift", squeeze=1.2)
    cx = -0.0625
    body = spline([(0.0, 0.0235), (0.0070, 0.0215), (0.0092, 0.0140), (0.0072, 0.0040), (0.0078, -0.0060), (0.0092, -0.0150), (0.0080, -0.0215), (0.0, -0.0235), (-0.0080, -0.0215), (-0.0092, -0.0150), (-0.0078, -0.0060), (-0.0072, 0.0040), (-0.0092, 0.0140), (-0.0070, 0.0215)], 0.0008, True)
    for sx in (-1, 1):
        for sy in (0.0125, -0.0140):
            d.shape(moved2(box2(0.0040, 0.0088, 0.0010), cx + sx * 0.0098, sy), "#1b1e22").line(moved2(box2(0.0040, 0.0088, 0.0010), cx + sx * 0.0098, sy), 0.0003, "#c8ccd0", True)
    d.shape(body + (cx, 0), "#c4c8cc").shape(body * (0.80, 0.86) + (cx, 0), "#4a4e53").shape(body * (0.66, 0.60) + (cx, -0.001), "#1a1d20")
    for y, sign in ((0.0128, "oil"), (0.0010, "temp"), (-0.0112, "power")):
        d.shape(moved2(box2(0.0084, 0.0084, 0.0010), cx, y), "#0e1410").line(moved2(box2(0.0084, 0.0084, 0.0010), cx, y), 0.0004, GREEN, True).icon(sign, cx, y, 0.0050, WHITE)
    # Right: oil and water, two half rings; fuel, a ring.
    x, y = 0.0985, 0.0215
    d.arc(x, y, 0.0140, 188, 330, 0.0006, "#5d6369").arc(x, y, 0.0140, 30, 172, 0.0006, "#5d6369")
    d.arc(x, y, 0.0137, 188, 262, 0.0013, GREEN).arc(x, y, 0.0137, 98, 172, 0.0013, GREEN)
    d.words("OIL", x - 0.0058, y + 0.0052, 0.0014, DIM, "bahnschrift").words("H2O", x + 0.0058, y + 0.0052, 0.0014, DIM, "bahnschrift")
    d.words("\u00b0C", x - 0.0058, y - 0.0042, 0.0018, WHITE, "bahnschrift").words("\u00b0C", x + 0.0058, y - 0.0042, 0.0018, WHITE, "bahnschrift")
    d.icon("oil", x - 0.0058, y + 0.0006, 0.0050, WHITE).icon("temp", x + 0.0058, y + 0.0006, 0.0050, WHITE)
    y = -0.0130
    d.arc(x, y, 0.0140, -180, 90, 0.0006, "#5d6369").arc(x, y, 0.0137, -180, 0, 0.0013, GREEN)
    d.words("312", x, y + 0.0020, 0.0032, WHITE, "bahnschrift", squeeze=1.2).words("km", x, y - 0.0028, 0.0015, WHITE, "bahnschrift", squeeze=1.2).icon("fuel", x + 0.0066, y - 0.0086, 0.0052, WHITE)
    d.words("E", x + 0.0002, y - 0.0168, 0.0016, DIM, "bahnschrift").words("F", x + 0.0170, y - 0.0002, 0.0016, DIM, "bahnschrift")
    # The lamps in the black sides, off.
    for sx in (-1, 1):
        for i, sign in enumerate(("belt", "park", "brake", "battery") if sx < 0 else ("lamp", "brake", "lock", "oil")):
            d.icon(sign, sx * 0.1460, 0.0100 - i * 0.0135, 0.0070, "#1c1614")
    d.done(lit=(0.95, 0.95, 0.95))
    # The numbers stand over the needle's glow.
    say = []
    for v in range(10):
        a = math.radians(float(REVS(v)))
        say.append(text(str(v), 0.0058, "bahnschrift", "C_White" if v < 9 else "C_Needle", z=0.0010).scale(1.22, 1, 1).move(0.0353 * math.sin(a), 0.0353 * math.cos(a)))
    return d.face(outline) + Geo.join(say)


def gauges():
    """What moves in the display."""
    glow, a = [], np.radians(np.linspace(0, -26, 14))
    r = np.linspace(0.0292, RING - 0.0012, 6)
    G = np.stack([np.stack([rr * np.sin(a), rr * np.cos(a), np.full(len(a), 0.0004)], 1) for rr in r])
    fade = (1 - np.linspace(0, 1, len(a))[None] ** 0.8) * np.linspace(0.45, 1.0, len(r))[:, None]
    wedge = strip(G, mat="C_Needle")
    n = np.cross(wedge.P[wedge.T[0, 1]] - wedge.P[wedge.T[0, 0]], wedge.P[wedge.T[0, 2]] - wedge.P[wedge.T[0, 0]])
    wedge = wedge if n[2] > 0 else wedge.flip()
    wedge = wedge.tint(np.clip(fade.reshape(-1, 1), 0.012, 1) * np.ones(3))
    bar_ = sheet2(rect(-0.00065, 0.0275, 0.00065, RING + 0.0004, 0.0003), mat="C_White", z=0.0007)
    car.needle("rpm", F, (wedge + bar_).aged(0, 0), [[0, float(REVS(0))], [9.35, float(REVS(9.35))]])
    dot = lambda r: (sheet2(circle(0.00105, 20, 0, r), mat="C_White", z=0.0005)).aged(0, 0)
    x = 0.0985
    car.needle("oil_temp", shifted(F, x, 0.0215), dot(0.0139), [[40, 188.0], [140, 330.0]])
    car.needle("water", shifted(F, x, 0.0215), dot(0.0139), [[40, 172.0], [130, 30.0]])
    car.needle("fuel", shifted(F, x, -0.0130), dot(0.0139), [[0, -180.0], [1, 90.0]])
    car.live("speed", shifted(F, 0.0112, -0.0008, 0.0006), 0.0260, 0.0130, "large")                                 # white, half as large again as the other cars' (GlpInstruments.cpp): the real one fills the ring
    car.live("gear", shifted(F, 0.0345, -0.0215, 0.0006), 0.0125, 0.0125, "amber")
    car.live("odo", shifted(F, -0.1010, 0.0145, 0.0006), 0.0250, 0.0036, "white")


# --- the column -------------------------------------------------------------------------------------------------------------------------------------------------------------
def column():
    o = rounded([(-0.050, -0.052), (0.050, -0.052), (0.058, -0.006), (0.046, 0.036), (-0.046, 0.036), (-0.058, -0.006)], [0.018, 0.018, 0.03, 0.020, 0.020, 0.03])
    body = plate(o, 0.215, 0.006, (), 0.012, arc=5, mat="C_Plastic").move(0, 0, -0.048)
    grip = dict(r=0.0036, tip=0.050, tip_r=0.0085, flat=0.62, square=0.35, mat="C_Vent", grip="C_Vent")
    left = stalk([(-0.045, 0.006, -0.072), (-0.080, 0.010, -0.070), (-0.120, 0.018, -0.064), (-0.170, 0.026, -0.058)], legend=(icon("beam", 0.0055, "C_White")), **grip)
    right = stalk([(0.045, 0.006, -0.072), (0.080, 0.010, -0.070), (0.120, 0.018, -0.064), (0.170, 0.026, -0.058)], legend=(icon("wiper", 0.0062, "C_White")), **grip)
    low = stalk([(-0.045, -0.026, -0.076), (-0.080, -0.034, -0.074), (-0.112, -0.044, -0.070), (-0.145, -0.052, -0.066)], legend=text("CRUISE", 0.0022, "arialbd", "C_White"), **dict(grip, tip=0.040, tip_r=0.0072))
    caps = Geo.join([sweep(np.array([(s * 0.1705, 0.0262, -0.0580), (s * 0.1735, 0.0268, -0.0576)]), box2(0.0165, 0.0105, 0.004), up=(0, 0, 1), mat="C_Silver") for s in (-1, 1)])
    car.add("Cabin_Dash", (body + left + right + low + caps).at(W))


# --- the console with the screen ------------------------------------------------------------------------------------------------------------------------------------------------
def console_outline():
    half = [(0.0, 0.1660), (0.0180, 0.1655), (0.0400, 0.1650), (0.0620, 0.1575), (0.0765, 0.1380), (0.0785, 0.1180), (0.0735, 0.0900), (0.0690, 0.0500), (0.0655, 0.0000), (0.0630, -0.0500), (0.0610, -0.0950), (0.0555, -0.1250), (0.0420, -0.1430), (0.0200, -0.1500)]
    o = spline(np.array(half + [(0.0, -0.1510)] + [(-x, y) for x, y in half[:0:-1]]), 0.005, True)
    return o if area2(o) > 0 else o[::-1]


def screen():
    o = console_outline()
    P = Plane(S, [wave(0.0002, 0.1, 4)])
    glass = rect(-0.0510, -0.0880, 0.0510, 0.0760, 0.0080)
    vents = [(eye_vent(0.0355, spin=9, depth=0.058), -0.0385, 0.1235), (eye_vent(0.0355, spin=-9, depth=0.058), 0.0385, 0.1235)]
    holes, things = fit(P, vents)
    keys = [(button(0.0215, 0.0125, 0.0012, 0.0022, 0.0006, mat="C_Vent", legend=l), x, y) for l, x, y in ((icon("left", 0.0042, "C_White"), -0.0365, -0.1020), (icon("lamp", 0.0048, "C_White"), -0.0350, -0.1170), (icon("right", 0.0042, "C_White"), 0.0365, -0.1020), (icon("seat", 0.0048, "C_White"), 0.0350, -0.1170))]
    dial_ = knob(0.0135, 0.0115, 36, 0.0003, mark=None, mat="C_Vent", cap="C_Gloss").geo + lathe(bent([(0.0150, 0.0002), (0.0150, 0.0032), (0.0137, 0.0036)], 0.0007, 4), 64, mat="C_Silver")
    more, more_things = fit(P, keys + [(Fitting(dial_, Hole(circle(0.0142, 56), 0.006, 0.0005)), 0.0, -0.1110)])
    front = panel(P, o, [Hole(glass, 0.0016, 0.0006)] + holes + more, 0.0035, 0.012, 0.008, mat="C_Satin")
    ui = Picture(car, "screen", 0.1016, 0.1636, 1024, "#0a0b0d", 0.14, 0.0)
    ui.words("21\u00b0", 0.0400, 0.0700, 0.0034, DIM, "bahnschrift").words("570S", -0.0380, 0.0700, 0.0030, DIM, "bahnschrift")
    ui.line([(-0.047, 0.0640), (0.047, 0.0640)], 0.0002, "#34383d")
    for i, (name, sign) in enumerate((("PHONE", "lock"), ("MEDIA", "fan"), ("RADIO", "horn"), ("NAV", "up"), ("CLIMATE", "snow"), ("CAR", "seat"))):
        x, y = -0.0310 + 0.0310 * (i % 3), 0.0395 - 0.0400 * (i // 3)
        b = moved2(rounded([(-0.0135, -0.0165), (0.0135, -0.0165), (0.0135, 0.0105), (0.0085, 0.0165), (-0.0135, 0.0165)], 0.0012), x, y)
        ui.shape(b, "#14171a").line(b, 0.0003, "#8a9198", True).icon(sign, x, y + 0.0035, 0.0095, WHITE).words(name, x, y - 0.0110, 0.0020, WHITE, "bahnschrift", squeeze=1.1)
    ui.line([(-0.047, -0.0260), (0.047, -0.0260)], 0.0002, "#34383d").words("BBC RADIO 6 MUSIC", 0.0, -0.0350, 0.0028, WHITE, "bahnschrift").words("94.9 FM", 0.0, -0.0415, 0.0022, ORANGE, "bahnschrift")
    ui.shape(moved2(box2(0.080, 0.0010, 0.0004), 0, -0.0500), "#2c3035").shape(moved2(box2(0.034, 0.0010, 0.0004), -0.023, -0.0500), ORANGE)
    ui.words("22.0\u00b0", -0.0340, -0.0660, 0.0042, WHITE, "bahnschrift").words("22.0\u00b0", 0.0340, -0.0660, 0.0042, WHITE, "bahnschrift").icon("fan", 0.0, -0.0660, 0.0075, WHITE)
    ui.done(lit=(0.85, 0.85, 0.85))
    pic = ui.face(moved2(rect(-0.0508, -0.0818, 0.0508, 0.0818, 0.0078), 0, 0), z=0.0).move(0, -0.0060, -0.0014).at(S)
    car.live("clock", shifted(S, 0.0, 0.0700 - 0.0060, -0.0014 + 0.0003), 0.0165, 0.0055)
    # The bright line round it: from vent to vent down the sides and round the foot.
    q = o[(o[:, 1] < 0.148) | (np.abs(o[:, 0]) > 0.0655)]
    i = int(np.argmax(np.linalg.norm(np.diff(np.vstack([q, q[:1]]), axis=0), axis=1)))
    q = np.roll(q, -(i + 1), 0)
    line = np.c_[beside(evenly(q, 0.005), 0.0006), np.full(len(evenly(q, 0.005)), -0.0022)]
    trim = sweep(line, box2(0.0030, 0.0062, 0.0013, 3), up=(0, 0, 1), ends="round", round_end=0.0008, scale=np.r_[0.3, np.ones(12), 0.3], mat="C_Silver").at(S)
    # The shell behind: the slab's back, deeper round the vents where it grows out of the dashboard.
    rows = []
    for k, (inn, z) in enumerate(((0.0, -0.0100), (-0.0012, -0.0200), (-0.0060, -0.0290), (-0.0140, -0.0320))):
        rows.append(np.c_[offset(o, inn), np.full(len(o), z)])
    back = strip(np.array(rows), closed=True, mat="C_Satin")
    m = back.P.mean(0)
    f = np.cross(back.P[back.T[:, 1]] - back.P[back.T[:, 0]], back.P[back.T[:, 2]] - back.P[back.T[:, 0]])
    back = back if ((back.P[back.T[:, 0]] - m) * f)[:, :2].sum() > 0 else back.flip()
    back = back + sheet2(rows[-1][:, :2], [circle(0.0335, 72, x, 0.1235) for x in (-0.0385, 0.0385)], mat="C_Satin", z=-0.0320).flip()
    top = o[o[:, 1] > 0.055]
    j = int(np.argmax(np.linalg.norm(np.diff(np.vstack([top, top[:1]]), axis=0), axis=1)))
    neck = offset(np.roll(top, -(j + 1), 0), -0.0010)
    neck = plate(neck, 0.100, 0.002, [Hole(circle(0.0335, 72, x, 0.1235), 0.080, 0.0006, "C_Dark", "C_Dark") for x in (-0.0385, 0.0385)], 0.012, mat="C_Satin").move(0, 0, -0.012)
    car.add("Cabin_Console", front + things + more_things + (back + neck).at(S) + trim + pic, 0.012)


# --- pillars, header, roof, the windscreen's border, the mirror -----------------------------------------------------------------------------------------------------------------
def pillars():
    ok = ~np.isnan(EDGE.S[:, 0]) & (EDGE.y <= 1.0)
    y, sa, we = EDGE.y[ok], EDGE.S[ok].copy(), EDGE.W[ok].copy()
    # The mirror's black corner at the window's front counts as window: there the trim runs straight on to the dashboard.
    low = y > 0.72
    k = np.polyfit(y[(y < 0.72) & (y > 0.45)], sa[(y < 0.72) & (y > 0.45)], 2)
    sa[low] = np.stack([np.polyval(k[:, 0], y[low]), np.polyval(k[:, 1], y[low])], 1)
    t = unit(we - sa)
    wide = np.linalg.norm(we - sa, axis=1)
    sa = we - t * np.clip(wide, 0.060, 0.090)[:, None]
    sa, we = even_out(y, sa), even_out(y, we)
    skin, door, glass_ = pillar_trim(y, sa, we, 0.024, 0.010, 0.022)
    skin = skin.lifted(wave(0.0005, 0.16, 6))
    trim = skin.sheet(0.012, "C_Nap")
    rubber = pipe(spline(door + (0.004, 0, 0.0005), 0.012), 0.0062, 10, mat="C_Rubber")
    dark = shade(skin, 0.0015)
    car.add("Cabin_Roof", trim + mirrored(trim) + rubber + mirrored(rubber), 0.018)
    car.add("Cabin_Shade", dark + mirrored(dark), 0.12)
    ahead = y > 0.425
    b = border(car, glass_edge(y[ahead], EDGE.G[ok][ahead]), (1, 0.0, 0), 0.021)
    car.add("Cabin_Roof", b + b.mirror(0).shift_uv(0.1, 0.2), 0.03)


HEAD = np.array([(0.0, 0.470), (0.10, 0.466), (0.20, 0.458), (0.30, 0.448), (0.40, 0.438), (0.50, 0.428), (0.56, 0.425)])


def roof():
    lining_ = roof_lining(car, 0.480, -0.46, 0.34)
    o = rect(0.002, 0.002, lining_.U - 0.002, lining_.V - 0.002, 0.004)
    car.add("Cabin_Roof", panel(lining_.lifted(wave(0.0006, 0.2, 12)), o, (), 0.0015, 0.004, 0.02, mat="C_Nap"), 0.028)
    slim_header(car, HEAD, mat="C_Nap")


def base_border():
    line = np.array([(x, base(x)[0] - 0.004, 0.12) for x in np.linspace(-0.735, 0.735, 60)])
    n = np.stack([-np.gradient(line[:, 1]), np.gradient(line[:, 0]), np.zeros(len(line))], 1)
    car.add("Cabin_Dash", border(car, line, -unit(n), 0.040), 0.03)
    # Between the dashboard's front edge and the border a slit of 3 mm showed the ground: a dark wall closes it.
    q = line[:, :2] + (0.0, 0.0008)
    z = np.array([car.shell.glass_over(a, b, 0.0) or np.nan for a, b in q])
    ok = ~np.isnan(z)
    z = np.interp(np.arange(len(z)), np.flatnonzero(ok), z[ok])
    low = np.array([base(x)[1] for x in q[:, 0]]) - 0.016
    wall = strip(np.array([np.c_[q, np.minimum(low, z - 0.012)], np.c_[q, z - 0.0020]]), mat="C_Trim")
    car.add("Cabin_Cover", wall + wall.flip().move(0, 0.0004, 0), 0.12)


def rear_mirror():
    at = np.array([0.0, 0.490, 0.4080])
    M = frame(at, unit(car.eye - at) + unit((0, -1, 0.0)))
    foot = np.array([0.0, 0.532, 0.0])
    foot[2] = car.shell.glass_over(foot[0], foot[1], 0.1) - 0.0010
    shape = rounded([(-0.120, -0.0270), (-0.100, -0.0350), (0.100, -0.0350), (0.120, -0.0270), (0.1235, 0.0270), (0.105, 0.0345), (-0.105, 0.0345), (-0.1235, 0.0270)], [0.012, 0.02, 0.02, 0.012, 0.012, 0.02, 0.02, 0.012])
    q = into(M, foot + (0, -0.006, -0.012))
    body, glass = mirror(shape, 0.030, 0.0042, 0.0014, [(0.0, 0.004, -0.028), tuple(np.array([0.0, 0.004, -0.028]) * 0.5 + q * 0.5 + (0, 0, -0.004)), tuple(q)], 0.0075, 0.0105, mat="C_Vent")
    slope = np.array([0, 0.02, car.shell.glass_over(0, foot[1] + 0.02, 0.1) - car.shell.glass_over(0, foot[1], 0.1)])
    down = unit(np.cross(unit(slope), (1, 0, 0)))
    down = down if down[2] < 0 else -down
    shoe = taper(box2(0.062, 0.070, 0.012, 5), box2(0.034, 0.036, 0.010, 5), 0.030, 0.004, mat="C_Vent").at(frame(foot, down, -unit(slope)))
    lamp = lathe(bent([(0.0022, 0.0), (0.0022, 0.0006), (0, 0.0006)], 0.0004, 3), 20, mat="C_Dark").move(0.0, -0.0322, 0.0010)
    car.add("Cabin_Mirror", (body + lamp).at(M) + shoe, 0.01)
    car.glass(shifted(M, z=0.0002), glass)


# --- the lower dashboard, light grey -------------------------------------------------------------------------------------------------------------------------------------------
def lower_dash():
    xs = (-0.772, -0.70, -0.60, -0.48, -0.36, -0.20, -0.08, 0.08, 0.20, 0.36, 0.52, 0.62, 0.70, 0.772)
    cage = []
    for x in xs:
        a, ey = abs(x), float(np.interp(x, KX, SHAPE["Ey"]))
        out = float(np.interp(a, (0, 0.10, 0.25, 0.45, 0.62, 0.772), (0.000, 0.004, 0.030, 0.034, 0.026, 0.012)))
        deep = float(np.interp(a, (0, 0.10, 0.25, 0.45, 0.62, 0.772), (0.055, 0.060, 0.092, 0.104, 0.140, 0.185)))
        cage.append([(x, ey + 0.090, -0.078 - deep * 1.10), (x, ey - out * 0.4 + 0.010, -0.074 - deep), (x, ey - out * 1.25, -0.074 - deep * 0.45), (x, ey - out * 0.75 + 0.002, -0.0755), (x, ey + 0.022, -0.0725)])
    skin = loft(cage, [0, 0.030, 0.055, 0.010, 0], 0.012, (0, 0, -0.1), 6)
    skin = skin.lifted(wave(0.0005, 0.16, 21))
    cut = [skin.find((x, 0.77, -0.12))[0] for x in (-0.552, 0.118, 0.560)]
    edges_ = [0.002] + cut + [skin.U - 0.002]
    car.add("Cabin_Dash", backing(skin, 0.010, skin.V - 0.012), 0.03)
    for i, (a, b) in enumerate(zip(edges_[:-1], edges_[1:])):
        o = rect(a + (0.0006 if i else 0), 0.002, b - (0.0006 if i < len(cut) else 0), skin.V - 0.002, 0.004)
        holes, things = [], Geo.join([])  if False else None
        if i == 0:
            at = skin.find((-0.665, 0.765, -0.118))
            holes, things = fit(skin, [(rocker(0.030, 0.046, legend=icon("park", 0.0090, "C_White"), mat="C_Vent"), *at)])
        g = panel(skin.lifted(pad(o, 0.0014, 0.010)), o, holes, 0.0020, 0.010, 0.020, mat="C_Grey")
        car.add("Cabin_Dash", g + things if things else g, 0.02)


# --- floor, footwells, the wall behind the seats ---------------------------------------------------------------------------------------------------------------------------------
def tub():
    cage = []
    for y, z, lift in ((1.02, -0.02, 0), (0.955, -0.18, 0), (0.915, -0.330, 1), (0.860, -0.425, 1), (0.70, -0.448, 1), (0.30, -0.450, 1), (-0.16, -0.445, 1), (-0.235, -0.40, 0.8), (-0.285, -0.20, 0), (-0.330, 0.08, 0), (-0.375, 0.225, 0), (-0.60, 0.262, 0)):
        side = -0.300 if lift else z
        w = float(np.interp(-y, (0.330, 0.375, 0.480, 0.600), (0.785, 0.668, 0.612, 0.560)))      # behind the door the shelf ends at the small window's foot: outside it lies the car's shoulder
        wide = (0.785, 0.712, 0.690) if w > 0.78 else (w, w - 0.012, w - 0.024)
        cage.append([(x, y, max(z, side) if abs(x) > 0.71 else z) for x in [-k for k in wide] + list(wide[::-1])])
    skin = loft(cage, [0, 0.02, 0.05, 0.05, 0.02, 0], 0.02, (0, 0.3, 0.3), 5)
    car.add("Cabin_Floor", skin.lifted(wave(0.0014, 0.22, 3)).sheet(0.045, "C_Carpet"), 0.06)
    rows = []                                                                 # beside the shelf, under the shoulder: a dark ledge, or the road shows between shelf and window
    for y in np.linspace(-0.360, -0.620, 10):
        w, z = float(np.interp(-y, (0.330, 0.375, 0.480, 0.600), (0.785, 0.668, 0.612, 0.560))), float(np.interp(-y, (0.330, 0.375, 0.600), (0.08, 0.225, 0.262)))
        rows.append([(w - 0.030, y, z - 0.010), (w + 0.020, y, z - 0.016), (0.780, y, z - 0.070)])
    ledge = strip(np.array(rows, float), mat="C_Trim")
    ledge = ledge + ledge.flip().move(0, 0, -0.0010)
    car.add("Cabin_Cover", ledge + ledge.mirror(0), 0.12)
    for s in (-1, 1):                                                         # mats with a bound edge
        o = rounded([(-0.205, -0.27), (0.195, -0.27), (0.205, 0.15), (0.150, 0.24), (-0.190, 0.24)], [0.05, 0.05, 0.04, 0.06, 0.05])
        P = Plane(frame((s * 0.385, 0.545, -0.4395), (0, 0, 1), (0, 1, 0)), [wave(0.0012, 0.15, 9)])
        car.add("Cabin_Floor", panel(P, o, (), 0.002, 0.006, 0.05, mat="C_Carpet").tint(0.9) + pipe(P.at(evenly(o, 0.012, True), 0.0006), 0.0024, 8, closed=True, mat="C_Hide"), 0.06)
    for x, w, h, z in ((X + 0.115, 0.052, 0.140, -0.300), (X - 0.030, 0.078, 0.066, -0.262)):
        o = box2(w, h, 0.008)
        holes = [Hole(moved2(box2(w * 0.62, 0.0052, 0.0025), 0, yy), 0.003, 0.0006, "C_Dark") for yy in np.arange(-h / 2 + 0.012, h / 2 - 0.008, 0.0125)]
        f = frame((x, 0.800, z), unit((0, -1, 0.42)), (0, 0, 1))
        car.add("Cabin_Floor", plate(o, 0.006, 0.0012, holes, 0.01, mat="C_Silver").at(f) + sweep(np.array([(x, 0.806, z + 0.02), (x, 0.88, z + 0.13), (x, 0.90, z + 0.26)]), box2(0.012, 0.022, 0.003), up=(0, -1, 0.3), mat="C_Plastic"), 0.06)


# --- the tunnel ------------------------------------------------------------------------------------------------------------------------------------------------------------------
def tunnel():
    rows_ = ((0.905, -0.300, 0.085), (0.800, -0.262, 0.084), (0.690, -0.238, 0.083), (0.560, -0.226, 0.082), (0.470, -0.212, 0.081), (0.405, -0.184, 0.080), (0.300, -0.166, 0.080), (0.225, -0.150, 0.080), (0.120, -0.128, 0.081), (0.000, -0.118, 0.081), (-0.110, -0.116, 0.080), (-0.200, -0.118, 0.078))
    cage = [[(-w - 0.030, y, -0.455), (-w - 0.012, y, z - 0.050), (-w, y, z), (w, y, z), (w + 0.012, y, z - 0.050), (w + 0.030, y, -0.455)] for y, z, w in rows_]
    skin = loft(cage, [0, 0.030, 0.016, 0.016, 0.030, 0], 0.012, ABOVE, 6).lifted(wave(0.0006, 0.18, 14))
    at = lambda x, y: skin.find((x, y, float(np.interp(-y, [-r[0] for r in rows_], [r[1] for r in rows_]))))
    ways = [at(x, y) for x, y in ((-0.055, 0.45), (0.055, 0.45), (0.055, 0.215), (-0.055, 0.215))]
    c = np.mean(ways, 0)
    # The switch plate: its own surface, a satin frame, a gloss floor.
    f = shifted(skin.frame(*at(0.0, 0.320)), z=0.001)
    if f[1, 1] < 0:
        f = shifted(f, spin=180)
    if abs(f[0, 1]) > 0.5:
        f = shifted(f, spin=-90 if f[0, 1] > 0 else 90)
    half = [(0.0, 0.1050), (0.018, 0.1035), (0.0355, 0.0930), (0.0425, 0.0730), (0.0400, 0.0400), (0.0350, 0.0100), (0.0330, -0.0500), (0.0325, -0.1000), (0.0280, -0.1060)]
    o = spline(np.array(half + [(0.0, -0.1070)] + [(-a, b) for a, b in half[:0:-1]]), 0.004, True)
    o = o if area2(o) > 0 else o[::-1]
    P = Plane(f)
    inner = offset(o, -0.0045)
    frame_ = panel(Plane(shifted(f, z=0.0075)), o, [Hole(offset(inner, 0.0002), 0.0030, 0.0008)], 0.0014, 0.014, 0.008, mat="C_Silver")
    Q = Plane(shifted(f, z=0.0055))
    def dial_(letter):
        ring = lathe(bent([(0.0165, -0.001), (0.0165, 0.0070), (0.0150, 0.0092), (0.0128, 0.0094), (0.0120, 0.0080)], [0, 0.0016, 0.0010, 0.0010, 0], 5), 72, mat="C_Silver")
        top = lathe(bent([(0.0122, 0.0074), (0.0119, 0.0088), (0.0, 0.0088)], 0.0008, 4), 56, mat="C_Gloss")
        say = text(letter, 0.0052, "bahnschrift", "C_White").move(0, 0, 0.0088) + ribbon(circle(0.0100, 30, start=35, end=145), 0.0006, mat="C_Needle").move(0, 0, 0.0088)
        return Fitting(ring + top + say, Hole(circle(0.0160, 56), 0.004, 0.0005))
    key = lambda w, h, l: button(w, h, 0.0016, 0.0016, 0.0006, mat="C_Vent", legend=l)
    red = lathe(bent([(0.0098, -0.001), (0.0098, 0.0022), (0.0086, 0.0032), (0.0, 0.0034)], 0.0010, 4), 56, mat="C_Red") + text("START", 0.0020, "arialbd", "C_White").move(0, 0.0018, 0.0034) + text("STOP", 0.0020, "arialbd", "C_White").move(0, -0.0018, 0.0034)
    red = red + lathe(bent([(0.0114, -0.001), (0.0114, 0.0016), (0.0100, 0.0018)], 0.0006, 3), 56, mat="C_Silver")
    word = lambda t, size=0.0022: text(t, size, "arialbd", "C_White")
    placed = [(dial_("H"), -0.0200, 0.0560), (dial_("P"), 0.0200, 0.0560), (Fitting(red, Hole(circle(0.0106, 48), 0.004, 0.0005)), 0.0, 0.0850), (key(0.021, 0.0095, word("ACTIVE")), 0.0, 0.0270),
              (key(0.0165, 0.0090, word("AERO", 0.0019)), -0.0195, 0.0270), (key(0.0165, 0.0090, word("MANUAL", 0.0018)), 0.0195, 0.0270)]
    placed += [(key(0.0480, 0.0150, text(t, 0.0060, "bahnschrift", m)), 0.0, y) for t, y, m in (("D", 0.0080, "C_White"), ("N", -0.0095, "C_Needle"), ("R", -0.0270, "C_White"))]
    placed += [(key(0.0480, 0.0110, word("LAUNCH")), 0.0, -0.0440), (key(0.0480, 0.0130, icon("hazard", 0.0080, "C_Red")), 0.0, -0.0600), (key(0.0225, 0.0140, icon("lock", 0.0070, "C_White")), -0.0128, -0.0785), (key(0.0225, 0.0140, icon("up", 0.0070, "C_White")), 0.0128, -0.0785)]
    holes, things = fit(Q, placed)
    car.add("Cabin_Console", frame_ + panel(Q, offset(inner, -0.0002), holes, 0.0006, 0.004, 0.008, mat="C_Gloss") + things, 0.012)
    # Leather over the tunnel, the armrest a pad of its own with a sewn edge.
    vc = [skin.find((x, 0.30, -0.166))[1] for x in (-0.079, 0.079)]
    v0, v1 = min(vc), max(vc)
    lines = [np.array([(0.02, v), (skin.U - 0.02, v)]) for v in (v0 - 0.004, v1 + 0.004)]
    hide = skin.lifted(*[groove(c_, 0.0010, 0.0016) for c_ in lines])
    ua = sorted(skin.find((0, y, z))[0] for y, z in ((0.185, -0.143), (-0.195, -0.118)))
    rest = rect(ua[0], v0 + 0.006, ua[1], v1 - 0.006, 0.030, 8)
    cup = [skin.find((x, 0.585, -0.228)) for x in (-0.0, 0.0)][0]
    hole_ = Hole(moved2(box2(0.170, 0.108, 0.030) if abs((skin.at([[cup[0] + 0.01, cup[1]]]) - skin.at([[cup[0], cup[1]]]))[0][1]) > 0.005 else box2(0.108, 0.170, 0.030), *cup), 0.055, 0.0040, "C_Plastic", "C_Plastic")
    over = panel(hide, rect(0.003, 0.003, skin.U - 0.003, skin.V - 0.003, 0.006), [hole_, Hole(offset(rest, 0.0008), 0.010, 0.0020)], 0.002, 0.006, 0.022, mat="C_Hide")
    car.add("Cabin_Console", over, 0.02)
    soft = skin.lifted(pad(rest, 0.012, 0.035), wave(0.0006, 0.1, 15))
    arm = panel(soft, rest, (), 0.0040, 0.012, 0.012, mat="C_Hide")
    car.add("Cabin_Console", arm + sewn(arm, soft, offset(rest, -0.010), 0.0054, 0.0040, 0.0007, closed=True, seed=5) + Geo.join([sewn(over, hide, beside(evenly(c_, 0.01), 0.004 * k), 0.0054, 0.0040, 0.0007, seed=8 + k) for c_, k in zip(lines, (1, -1))]), 0.016)
    plaque = moved2(box2(0.052, 0.0165, 0.004), 0, 0)
    pf = shifted(skin.frame(*skin.find((0.0, 0.745, -0.25))), z=0.0008)
    car.add("Cabin_Console", (plate(plaque, 0.0022, 0.0006, mat="C_Silver") + text("570S", 0.0072, "ariali", "C_Dark")).at(frame(pf[:3, 3], pf[:3, 2], (0, 1, 0))), 0.01)


# --- the doors -------------------------------------------------------------------------------------------------------------------------------------------------------------------
BELT = np.array([(0.985, -0.786, 0.138), (0.80, -0.784, 0.145), (0.60, -0.780, 0.145), (0.45, -0.772, 0.145), (0.40, -0.767, 0.149), (0.30, -0.758, 0.156), (0.20, -0.744, 0.171), (0.10, -0.734, 0.181), (0.00, -0.722, 0.194), (-0.10, -0.709, 0.207), (-0.20, -0.696, 0.219), (-0.30, -0.676, 0.224)])[::-1]


def door_skin():
    cage = []
    for y in (0.985, 0.88, 0.76, 0.64, 0.52, 0.40, 0.28, 0.16, 0.04, -0.08, -0.19, -0.29):
        x, z = (float(np.interp(y, BELT[:, 0], BELT[:, k])) for k in (1, 2))
        arm = float(np.interp(y, (-0.29, -0.10, 0.10, 0.35, 0.60, 0.80, 0.985), (0.050, 0.070, 0.078, 0.074, 0.046, 0.030, 0.022)))
        cage.append([(x + 0.0040, y, z - 0.004), (x + 0.0100, y, z + 0.0085), (x + 0.0460, y, z + 0.0050), (x + 0.0330, y, z - 0.070), (x + 0.018 + arm * 0.45, y, -0.020 + 0.25 * (z - 0.145)), (x + arm + 0.004, y, -0.080 + 0.2 * (z - 0.145)), (x + arm, y, -0.125), (x + 0.024, y, -0.200), (-0.768, y, -0.330)])
    return loft(cage, [0, 0.0055, 0.018, 0.05, 0.05, 0.022, 0.030, 0.045, 0], 0.012, (0, 0.35, 0.10), 6)


def door():
    skin = door_skin()
    y_first = skin.at([[0.02, skin.V / 2]])[0][1] > skin.at([[skin.U - 0.02, skin.V / 2]])[0][1]
    find = lambda pts: spline(np.array([skin.find(p) for p in pts]), 0.010)
    xb = lambda y: float(np.interp(y, BELT[:, 0], BELT[:, 1]))
    zb = lambda y: float(np.interp(y, BELT[:, 0], BELT[:, 2]))
    ys = np.linspace(0.975, -0.28, 14)
    upper = find([(xb(y) + 0.036, y, zb(y) - np.interp(y, (-0.28, 0.4, 0.975), (0.075, 0.045, 0.030))) for y in ys])
    lower = find([(xb(y) + np.interp(y, (-0.28, 0.35, 0.8), (0.06, 0.07, 0.035)), y, np.interp(y, (-0.28, 0.0, 0.40, 0.70, 0.975), (-0.165, -0.150, -0.135, -0.115, -0.080))) for y in ys])
    U, V, k = skin.U, skin.V, 0.0006
    a = lambda c: c[np.argsort(c[:, 0])]
    upper, lower = a(upper), a(lower)
    clip_ = lambda c: c[(c[:, 0] > 0.004) & (c[:, 0] < U - 0.004)]
    upper, lower = clip_(upper), clip_(lower)
    # v runs down the door here (the window's edge at v = 0) when u runs back.
    seam_up = upper - (0, 0.0075)
    top_o = region([(0.003, 0.002), (U - 0.003, 0.002)], [(U - 0.003, upper[-1][1] - k), *(upper - (0, k))[::-1], (0.003, upper[0][1] - k)])
    band_o = region([(0.003, upper[0][1] + k), *(upper + (0, k)), (U - 0.003, upper[-1][1] + k)], [(U - 0.003, lower[-1][1] - k), *(lower - (0, k))[::-1], (0.003, lower[0][1] - k)])
    low_o = region([(0.003, lower[0][1] + k), *(lower + (0, k)), (U - 0.003, lower[-1][1] + k)], [(U - 0.003, V - 0.003), (0.003, V - 0.003)])
    if skin.find((xb(0.4) + 0.02, 0.40, -0.25))[1] < skin.find((xb(0.4) + 0.02, 0.40, 0.10))[1]:
        raise SystemExit("the door's skin runs the other way: turn its panels round")
    # The dark almond in the light band: speaker in front, the pull behind.
    eye_ = [(0.86, 0.020), (0.80, 0.062), (0.70, 0.078), (0.58, 0.074), (0.44, 0.050), (0.30, 0.012), (0.20, -0.022), (0.30, -0.030), (0.45, -0.026), (0.60, -0.022), (0.74, -0.018), (0.83, -0.004)]
    almond = spline(np.array([skin.find((xb(y) + 0.040, y, z)) for y, z in eye_]), 0.008, True)
    almond = almond if area2(almond) > 0 else almond[::-1]
    band = skin.lifted(pad(band_o, 0.0026, 0.014), wave(0.0005, 0.14, 31))
    keys, keys_ = [], []
    at = skin.find((xb(0.36) + 0.080, 0.330, -0.060))
    spin = 0.0
    sw = [(rocker(0.030, 0.020, mat="C_Vent", legend=icon("up" if y_first else "up", 0.0060, "C_White")), at[0] + dx, at[1] + 0.004, spin) for dx in (-0.018, 0.018)]
    keys, keys_ = fit(band, sw)
    piece = panel(band, band_o, [Hole(offset(almond, 0.0008), 0.008, 0.0025)] + keys, 0.0022, 0.010, 0.014, mat="C_Grey") + keys_
    dark = skin.lifted(Lift(lambda uv: np.full(len(uv), -0.0035)), wave(0.0003, 0.12, 33))
    mid = np.array(skin.find((xb(0.70) + 0.036, 0.700, 0.034)))
    speaker = circle(0.040, 40, *mid)
    holes = grille(speaker, 0.0011, 0.0046)
    piece = piece + panel(dark, almond, holes, 0.0020, 0.008, 0.014, mat="C_Hide")
    ring_ = dark.at(offset(speaker, 0.0030), 0.0004)
    piece = piece + pipe(ring_, 0.0014, 8, closed=True, mat="C_Satin")
    line = offset(almond, 0.0007)
    piece = piece + sweep(band.at(evenly(line, 0.006, True), 0.0004), box2(0.0030, 0.0032, 0.0012, 3), up=skin.normal(evenly(line, 0.006, True)), closed=True, mat="C_Satin")
    # The release lever: a bright blade in a recess at the almond's end.
    f = dark.frame(*skin.find((xb(0.40) + 0.040, 0.400, 0.018)))
    lever = plate(rounded([(-0.045, -0.006), (0.045, -0.009), (0.045, 0.009), (-0.045, 0.006)], [0.005, 0.008, 0.008, 0.005]), 0.006, 0.0014, step=0.006, mat="C_Silver").at(shifted(f, z=0.012, nod=6))
    foot_ = block(0.030, 0.010, 0.010, 0.003, 0.0010, mat="C_Vent").at(f)
    piece = piece + lever + foot_
    roll = skin.lifted(pad(top_o, 0.0020, 0.012), wave(0.0006, 0.16, 34))
    lowr = skin.lifted(pad(low_o, 0.0020, 0.012), wave(0.0008, 0.18, 35))
    top_ = panel(roll, top_o, (), 0.0022, 0.010, 0.016, mat="C_Suede")
    piece = piece + top_ + sewn(top_, roll, seam_up[(seam_up[:, 0] > 0.012) & (seam_up[:, 0] < U - 0.012)], 0.0052, 0.0038, 0.00066, seed=36)
    net = region([skin.find((xb(y) + 0.02, y, z)) for y, z in ((0.62, -0.215), (0.10, -0.215))], [skin.find((xb(y) + 0.02, y, z)) for y, z in ((0.10, -0.285), (0.62, -0.285))], r=0.02)
    piece = piece + panel(lowr, low_o, [Hole(net, 0.030, 0.0035, "C_Carpet", "C_Hide")], 0.0022, 0.010, 0.022, mat="C_Hide")
    piece = piece + backing(skin, 0.055, V - 0.004, 0.034)
    # The window's lower seal and the mirror's corner with its small loudspeaker.
    waist = np.array([(xb(y) + 0.0050, y, zb(y) + 0.0068) for y in np.linspace(0.93, -0.28, 40)])
    piece = piece + sweep(waist, box2(0.009, 0.012, 0.003, 3), up=(0.25, 0, 1), mat="C_Rubber")
    sail = [(0.985, 0.142), (0.765, 0.146), (0.790, 0.170), (0.870, 0.208), (0.935, 0.214), (0.975, 0.185)]
    def sail_at(y, z):
        lo, hi = np.array([xb(y) + 0.010, zb(y)]), np.array([np.interp(y, (0.75, 0.85, 0.95, 1.0), (-0.690, -0.722, -0.752, -0.770)), np.interp(y, (0.75, 0.85, 0.95, 1.0), (0.265, 0.226, 0.180, 0.150))])
        t = (z - lo[1]) / max(hi[1] - lo[1], 0.02)
        return (lo[0] + (hi[0] - lo[0]) * t, y, z)
    c = np.array([sail_at(y, z) for y, z in sail])
    n = unit(np.cross(c[2] - c[0], c[1] - c[0]))
    n = n if n[0] > 0 else -n
    P = Plane(frame(c.mean(0) + n * 0.006, n, (0, 0, 1)))
    o = np.array([P.find(q) for q in c])
    o = rounded(o if area2(o) > 0 else o[::-1], [0.004, 0.010, 0.02, 0.02, 0.02, 0.01] if area2(o) > 0 else 0.010)
    tw = P.find(sail_at(0.865, 0.174))
    piece = piece + panel(P, o, grille(circle(0.0125, 30, *tw), 0.0009, 0.0036), 0.0030, 0.012, 0.008, mat="C_Vent") + pipe(P.at(circle(0.0150, 48, *tw), 0.0003), 0.0009, 8, closed=True, mat="C_Satin")
    for s, g in ((-1, piece), (1, mirrored(piece))):
        car.add("Cabin_Door_L" if s < 0 else "Cabin_Door_R", g, 0.018)
    dark = shade(skin, 0.0360, 0.045)                                         # behind the pocket, or it darkens the baked light of what lies in the door
    car.add("Cabin_Shade", dark + mirrored(dark), 0.12)


def seats():
    car.add("Cabin_Seats", seat(car, X - 0.012, "C_Suede", "C_Grey", "C_Vent") + seat(car, -X + 0.012, "C_Suede", "C_Grey", "C_Vent").shift_uv(0.11, 0.07), 0.050)
    for s in (-1, 1):
        # The belt: from the body's side over the shoulder to the buckle by the tunnel, lying on the seat.
        path = [(s * 0.655, -0.235, 0.215), (s * 0.600, -0.120, 0.190), (s * 0.560, -0.040, 0.090), (s * 0.545, 0.030, -0.060), (s * 0.555, 0.110, -0.215), (s * 0.640, 0.135, -0.330)]
        nor = [(-s * 0.3, 0.5, 0.8), (-s * 0.1, 0.8, 0.5), (0, 1, 0.3), (0, 1, 0.2), (0, 0.9, 0.3), (-s * 0.4, 0.8, 0.3)]
        car.add("Cabin_Seats", belt(path, nor), 0.050)


only = next((a[5:].split(",") for a in sys.argv if a.startswith("only=")), None)
want = lambda n: only is None or n in only
if want("wheel"):
    car.steering(W, wheel())
if want("dash"):
    dash()
    base_border()
if want("binnacle"):
    binnacle()
    hood()
    gauges()
    column()
if want("screen"):
    screen()
if want("roof"):
    pillars()
    roof()
if want("mirror"):
    rear_mirror()
if want("paint"):
    car.add("Cabin_Cover", cover_paint(car, "C_Trim"), 0.12)
if want("lower"):
    lower_dash()
if want("tub"):
    tub()
if want("tunnel"):
    tunnel()
if want("door"):
    door()
if want("seats"):
    seats()
if only is None:
    car.sees({"revs": (F, 0.046), "left": (shifted(F, -0.10, 0), 0.022), "right": (shifted(F, 0.098, 0), 0.022)})
    for n, p in (("display", F[:3, 3]), ("wheel's top", W[:3, 3] + W[:3, 1] * 0.176), ("screen", S[:3, 3]), ("mirror", (0, 0.49, 0.408))):
        log(f"  {n} in the picture at {look(car, p)}")
    car.slice(x=X, name="new_x", low=(0.35, -0.15), high=(1.45, 0.55))
    car.slice(x=0.0, name="new_0", low=(0.35, -0.25), high=(1.45, 0.55))
keep_in(car)
clear_of_arch(car)
tuck(car)                                                                 # the doors as well: the mirrors' corner plates came through the paint and lay on it as light lines
behind_glass(car, "Cabin_Roof", [((s * 0.63 - 0.13, 0.42, 0.15), (s * 0.63 + 0.13, 0.98, 0.45)) for s in (-1, 1)])   # the pillars' cloth came through the windscreen beside its black border: light teeth along the pillar
car.finish(occlusion=not QUICK, windows=1.0, floor=0.12, floors={"Cabin_Roof": 0.9}, to=None if "to=car" in sys.argv or only is None else car.work + "/trial")
