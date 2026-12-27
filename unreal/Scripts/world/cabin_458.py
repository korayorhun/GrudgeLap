"""The 458's cabin (Ferrari 458 Italia, 2009-15), from photographs: a black leather dashboard over a tan lower one, the yellow rev counter in its own tube between two screens under one hood,
tall slanted vents in satin grey pods either side of it, the pod with the knobs and the second vent in the middle, a strip of carbon in front of the passenger, the wheel with its red start
button, the manettino and a carbon top.

blender --background --factory-startup --python cabin_458.py [-- quick] [only=dash,wheel]     (quick: no occlusion)"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cabin_coupe import *  # noqa: E402,F403
from cabin_tuck import clear_of_arch, tuck  # noqa: E402

QUICK = "quick" in sys.argv
car = start("458")
car.drop(node=r"^(Object_(14|8|6|10|4|12)|Seat_Object_16|RearViewMirror)$")

car.material("C_Hide", "leather_fine", 0.031, rough=1.05)
car.material("C_Tan", "leather_fine", (0.300, 0.135, 0.058))
car.material("C_Nap", "alcantara", 0.080, fuzz=0.55)                            # roof and pillars: charcoal in the photographs, but at 0.036 they were a black hole over the road (as in the v8)
car.material("C_Wheel", "leather_wheel", 0.030)
car.material("C_Spoke", "carbon", 0.62, rough=0.85)
car.material("C_Thread", "thread", (0.52, 0.36, 0.20))
car.material("C_Satin", "metal_flake", (0.185, 0.181, 0.176), rough=0.95, metal=0.85, panes=1.0)       # the pods: a dark metallic paint, satin, with a flake one sees
car.material("C_Alu", "metal_satin", (0.30, 0.295, 0.29), rough=1.15, panes=0.6)       # the wheel's plate and the paddles
car.material("C_Silver", "metal_satin", (0.55, 0.56, 0.58), rough=0.95, panes=0.8)
car.material("C_Vent", "plastic_fine", 0.030, rough=0.95, bump=0.35)
car.material("C_Gloss", "gloss_black", 0.030)
car.material("C_Frit", "gloss_black", 0.030, rough=1.6)
car.material("C_Trim", "plastic_fine", 0.030, rough=1.2, bump=0.5)
# Red at night too: a lighter glow (.9, .3, .2) went to pale pink in the film curve, which on the yellow dial is no needle at all.
car.material("C_Needle", "plain", (0.70, 0.035, 0.015), rough=0.9, specular=0.15, lit=(0.75, 0.02, 0.01))
car.material("C_Red", "gloss_black", (0.45, 0.010, 0.010))
car.material("C_Carpet", "carpet", (0.120, 0.068, 0.038))
car.material("C_Belt", "cloth_a", 0.034)
car.material("C_White", "plain", (0.80, 0.80, 0.80), rough=0.5, lit=0.9)


def add(node, geo, size=0.015, angle=42.0, put=car.add):
    """The library's add() keeps the smallest `size` named for a node; nothing here needs finer pieces than 32 mm for its occlusion."""
    return put(node, geo, max(size, 0.032), angle)


car.add = add
car.seat(eye=(-0.3577, 0.0300, 0.3300))                                       # a little forward and lower than in the old model: the windscreen's upper edge then stands where a driver sees it
X = -0.358                                                                    # the driver's middle
tilt = lambda deg: (0, -math.cos(math.radians(deg)), math.sin(math.radians(deg)))
W = frame((X, 0.500, 0.085), tilt(20))                                        # the wheel's hub
F = frame((X, 0.752, 0.090), tilt(17))                                        # the screens' plane
EDGE = Frame(car, (1.05, 1.02, 1.00, 0.97, 0.94, 0.90, 0.85, 0.80, 0.75, 0.70, 0.65, 0.60, 0.55, 0.50, 0.46, 0.43, 0.40, 0.35, 0.30, 0.20, 0.10, 0.0, -0.10, -0.20))
turnd = lambda o: np.asarray(o, float) if area2(np.asarray(o, float)) > 0 else np.asarray(o, float)[::-1]
flipx = lambda o: np.asarray(o, float)[::-1] * (-1, 1)


def horse(size, x=0.0, y=0.0):
    """A rearing horse as a plain silhouette: outlines, size its height."""
    limbs = [([(0.15, -0.14), (0.05, 0.00), (-0.10, 0.17)], [0.27, 0.215, 0.215]), ([(0.16, -0.15), (0.215, -0.29), (0.125, -0.385), (0.165, -0.545), (0.085, -0.595)], [0.22, 0.125, 0.065, 0.050, 0.062]),
             ([(0.09, -0.17), (-0.005, -0.300), (0.070, -0.430), (-0.030, -0.545), (-0.105, -0.545)], [0.20, 0.115, 0.060, 0.048, 0.060]), ([(-0.12, 0.13), (-0.30, 0.155), (-0.335, 0.015), (-0.405, -0.015)], [0.15, 0.080, 0.050, 0.056]),
             ([(-0.08, 0.08), (-0.235, 0.010), (-0.225, -0.125), (-0.300, -0.160)], [0.15, 0.080, 0.050, 0.056]), ([(-0.10, 0.17), (-0.055, 0.335), (-0.115, 0.470)], [0.22, 0.165, 0.115]), ([(-0.105, 0.485), (-0.200, 0.445), (-0.290, 0.395)], [0.115, 0.092, 0.060]),
             ([(-0.095, 0.500), (-0.080, 0.575)], [0.050, 0.016]), ([(-0.045, 0.460), (0.035, 0.400), (0.045, 0.300), (0.100, 0.215)], [0.060, 0.070, 0.060, 0.016]), ([(0.225, -0.080), (0.330, 0.010), (0.340, 0.130), (0.265, 0.220), (0.300, 0.330), (0.395, 0.385)], [0.050, 0.060, 0.080, 0.090, 0.072, 0.016])]
    return [np.asarray(stroke2(np.array(p) * size + (x, y), np.array(w) * size)) for p, w in limbs]


# --- the steering wheel: 366 mm, black leather, thumb rests, a carbon top with the row of lights, a satin plate with the switches round the airbag ---------------------------------
def wheel():
    stubs = [Stub(1.5, 0.122, 0.0520, 0.0140, 0.020, -0.0040), Stub(178.5, 0.122, 0.0520, 0.0140, 0.020, -0.0040), Stub(270.0, 0.120, 0.0640, 0.0130, 0.014, -0.0040)]
    grip, _ = rim(0.183, 0.0168, 0.0156, stubs, bulges=[(44, 0.0042, 8), (136, 0.0042, 8)], flat=0.166, voxel=0.0025, seam=58.0, thread=0.00075, pitch=0.0050, seed=4)
    at = np.degrees(np.arctan2(grip.P[grip.T].mean(1)[:, 1], grip.P[grip.T].mean(1)[:, 0]))
    top = (at > 55) & (at < 125)
    grip.UV[:] *= 1.45                                                        # the wheel's hide is finer than the tile's
    names = list(grip.names) + ["C_Spoke"]
    thread_ = grip.M == names.index("C_Thread")
    M = np.where(top & ~thread_, len(names) - 1, grip.M)
    keep = ~(thread_ & (top | (np.abs(at - 1.5) < 18) | (np.abs(at) > 160)))      # no loose ends where the spokes come in
    grip = Geo(grip.P, grip.T[keep], grip.UV, C=grip.C, A=grip.A, M=M[keep], names=names)
    for a in (22, 158):
        grip = grip.worn((0.166 * math.cos(math.radians(a)), 0.166 * math.sin(math.radians(a)), 0.010), 0.045, 1.2)
    parts = [grip]
    R = 0.183 - 0.0168
    skin_ = BVHTree.FromPolygons(grip.P.tolist(), grip.T[grip.M != names.index("C_Thread")].tolist())
    for deg in (55, 125, -1.5, 181.5):                                        # where leather and carbon meet, and the halves of the leather: a thin black line all round
        c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
        k = np.radians(np.linspace(0, 360, 41)[:-1])
        middle, ways = np.array([R * c, R * s, 0.0]), np.stack([np.cos(k) * c, np.cos(k) * s, np.sin(k)], 1)
        out = [skin_.ray_cast(Vector(middle + w * 0.004), Vector(w), 0.040) for w in ways]
        if any(h[0] is None for h in out):
            log(f"  the wheel's parting line at {deg} degrees finds no rim")
            continue
        parts.append(pipe(np.array([np.array(h[0]) for h in out]) - ways * 0.0002, 0.0006, 8, closed=True, mat="C_Thread").tint(0.05))      # as thread: it must not darken the leather it lies on
    lights = R * np.stack([np.cos(np.radians(np.linspace(107, 73, 30))), np.sin(np.radians(np.linspace(107, 73, 30)))], 1)
    parts.append(sweep(np.c_[lights, np.full(30, 0.0150)], box2(0.0110, 0.0030, 0.0013, 3), up=(0, 0, 1), ends="round", round_end=0.004, mat="C_Gloss"))
    # The plate.
    half = [(0.0, 0.040), (0.060, 0.038), (0.074, 0.0345), (0.108, 0.0265), (0.1240, 0.0230), (0.1240, -0.0240), (0.102, -0.0270), (0.104, -0.0500), (0.1015, -0.0720), (0.0860, -0.0900), (0.0620, -0.0965), (0.0440, -0.0960), (0.0330, -0.1040), (0.0300, -0.1240)]
    o = np.array(half + [(-x, y) for x, y in half[::-1] if x > 0])
    o = turnd(rounded(o, [0.0] + [0.03, 0.02, 0.01, 0.002, 0.002, 0.010, 0.02, 0.018, 0.012, 0.012, 0.012, 0.012, 0.002] + [0.002, 0.012, 0.012, 0.012, 0.012, 0.018, 0.02, 0.010, 0.002, 0.002, 0.01, 0.02, 0.03]))
    parts.append(slab(o, -0.0115, 0.0030, 0.0032).mesh(0.0026, "C_Alu"))
    # The airbag: one soft, domed leather piece.
    bag = [(0.0, 0.0570), (0.045, 0.0535), (0.0680, 0.0440), (0.0790, 0.0220), (0.0800, -0.0040), (0.0690, -0.0380), (0.0480, -0.0730), (0.0290, -0.0850), (0.0, -0.0870)]
    bo = turnd(spline(np.array(bag + [(-x, y) for x, y in bag[-2:0:-1]]), 0.004, True))
    pad_ = slab(bo, -0.012, 0.0175, 0.0105).mesh(0.0030, "C_Hide")
    crown = lambda P: P + np.stack([0 * P[:, 0], 0 * P[:, 0], np.where(P[:, 2] > 0, 1, 0) * 0.0085 * np.clip(1 - (P[:, 0] / 0.080) ** 2, 0, 1) * np.clip(1 - ((P[:, 1] + 0.012) / 0.075) ** 2, 0, 1)], 1)
    pad_.UV[:] *= 1.7
    parts.append(pad_.map(crown))
    parts.append(plate(offset(bo, 0.0016), 0.010, 0.0008, step=0.01, mat="C_Dark").move(0, 0, 0.0042))
    badge = Picture(car, "badge", 0.0420, 0.0420, 1024, "#f0b400", 0.24)
    for limb in horse(0.0268, 0.0004, 0.0002):
        badge.shape(limb, "#0a0a0a")
    badge.done()
    top_ = 0.0175 + 0.0085 * 0.93
    parts.append(lathe(bent([(0.0290, top_ - 0.006), (0.0290, top_ - 0.0004), (0.0272, top_ + 0.0010), (0.0, top_ + 0.0016)], [0, 0.0012, 0.02, 0], 5), 96, mat="C_Gloss"))
    parts.append(badge.face(circle(0.0200, 72)).move(0, 0, top_ + 0.0019))
    parts.append(text("AIRBAG", 0.0032, "arial", "C_Trim").move(0, -0.0560, 0).split(0.003).map(lambda P: P + np.stack([0 * P[:, 0], 0 * P[:, 0], 0.0177 + 0.0085 * (1 - (P[:, 0] / 0.08) ** 2) * (1 - ((P[:, 1] + 0.012) / 0.075) ** 2)], 1)))
    # The switches on it.
    Z = 0.0030
    blade = [(-0.1080, 0.0270), (-0.0840, 0.0290), (-0.0860, 0.0175), (-0.0930, 0.0120), (-0.0975, 0.0010), (-0.1185, 0.0020), (-0.1140, 0.0110)]
    wing = [(-0.1215, -0.0225), (-0.1000, -0.0245), (-0.0985, -0.0350), (-0.1070, -0.0450), (-0.1120, -0.0450), (-0.1215, -0.0310)]
    for s in (1, -1):
        k = lambda q: turnd(rounded(turnd(np.array(q) * (s, 1)), 0.0032))
        parts.append(plate(k(blade), 0.0085, 0.0010, step=0.006, mat="C_Vent").move(0, 0, Z + 0.0062))
        parts.append(plate(k(wing), 0.0085, 0.0010, step=0.006, mat="C_Vent").move(0, 0, Z + 0.0050))
        parts.append(icon("left" if s > 0 else "right", 0.0055, "C_White").move(-0.1080 * s, 0.0072, Z + 0.0063))
        parts.append(icon("beam" if s > 0 else "wiper", 0.0060, "C_White").move(-0.1098 * s, -0.0305, Z + 0.0051))
    ring = lambda r, h, mat: lathe(bent([(r, -0.001), (r, h * 0.8), (r - 0.0008, h), (r - 0.0022, h), (r - 0.0026, h - 0.0012)], [0, 0.0006, 0.0005, 0.0005, 0], 4), 64, mat=mat)
    face = lambda r, h, mat: lathe(bent([(r, 0.0), (r, h - 0.0008), (r - 0.0010, h), (0.0, h + 0.0004)], [0, 0.0006, 0.004, 0], 4), 56, mat=mat)
    parts.append((ring(0.0116, 0.0030, "C_Dark") + face(0.0090, 0.0030, "C_Vent") + ribbon(circle(0.0074, 40), 0.0004, True, "C_White").tint(0.10, 0.22, 0.75).move(0, 0, 0.0034) + ribbon(np.array([(-0.0030, -0.0032), (0.0030, 0.0032)]), 0.0011, mat="C_White").move(0, 0, 0.0034)).move(-0.0905, -0.0500, Z))
    parts.append((ring(0.0140, 0.0030, "C_Silver") + face(0.0114, 0.0040, "C_Red") + text("ENGINE", 0.0024, "arialbd", "C_White").move(0, 0.0018, 0.0044) + text("START", 0.0024, "arialbd", "C_White").move(0, -0.0018, 0.0044)).move(-0.0735, -0.0785, Z))
    base_ = turnd(rounded(np.array([(0.0620, -0.0590), (0.0720, -0.0470), (0.0975, -0.0455), (0.1000, -0.0560), (0.0970, -0.0760), (0.0840, -0.0880), (0.0610, -0.0925), (0.0560, -0.0800)]), 0.0060))
    parts.append(plate(base_, 0.004, 0.0009, step=0.008, mat="C_Vent").move(0, 0, Z + 0.0014))
    m = np.array([0.0815, -0.0700])
    parts.append(face(0.0132, 0.0030, "C_Silver").move(*m, Z + 0.0014))
    lever = (bar(0.0245, 0.0088, 0.0100, 0.0026).melt(ball(0.0056, (-0.0085, 0, -0.001)), 0.002)).mesh(0.0010, "C_Red").turn(-38).move(*m, Z + 0.0085)
    parts.append(lever + ribbon(np.array([(0.004, 0), (0.0105, 0)]), 0.0009, mat="C_White").turn(-38).move(*m, Z + 0.0137))
    for word, x, y, c in (("WET", 0.0655, -0.0860, (0.15, 0.55, 1.0)), ("SPORT", 0.0640, -0.0745, (0.9, 0.9, 0.9)), ("RACE", 0.0675, -0.0610, (1.0, 0.85, 0.1)), ("CT OFF", 0.0790, -0.0520, (1.0, 0.45, 0.05)), ("ESC OFF", 0.0915, -0.0535, (1.0, 0.12, 0.05))):
        parts.append(text(word, 0.0015, "arialbd", "C_White").tint(*c).move(x, y, Z + 0.0015))
    parts.append(lathe(bent([(0.0480, -0.080), (0.0480, -0.030), (0.0500, -0.0110)], [0, 0.006, 0], 4), 72, mat="C_Trim"))
    return Geo.join(parts)


def paddles():
    """The two long blades behind the wheel; they stand still, on the column."""
    o = [(-0.1160, 0.1080), (-0.1120, 0.1010), (-0.1190, 0.0600), (-0.1270, 0.0150), (-0.1250, -0.0350), (-0.1210, -0.0620), (-0.1280, -0.0700), (-0.1370, -0.0600), (-0.1430, -0.0200), (-0.1430, 0.0250), (-0.1350, 0.0760)]
    o = turnd(rounded(np.array(o), [0.003, 0.003, 0.05, 0.04, 0.04, 0.004, 0.006, 0.012, 0.04, 0.05, 0.05]))
    g = plate(o, 0.0046, 0.0013, step=0.007, mat="C_Alu").split(0.012).map(lambda P: P + np.stack([0 * P[:, 0], 0 * P[:, 0], -0.0330 + 1.4 * np.clip(P[:, 1] - 0.03, 0, 1) ** 2 + 0.10 * (P[:, 0] + 0.13)], 1))
    arm = sweep(np.array([(-0.045, -0.010, -0.052), (-0.080, -0.008, -0.050), (-0.127, -0.006, -0.040)]), box2(0.012, 0.030, 0.004), up=(0, 0, 1), mat="C_Trim")
    both = g + arm
    say = text("DOWN", 0.0024, "arialbd", "C_White").move(-0.1345, -0.0100, -0.0330) + text("UP", 0.0024, "arialbd", "C_White").move(0.1345, -0.0100, -0.0330)
    return both + both.mirror(0).shift_uv(0.11, 0.05) + say


# --- the dashboard's skin: black leather from door to door, falling back behind the instruments ----------------------------------------------------------------------------------
KX = (-0.785, -0.66, -0.575, -0.520, -0.36, -0.215, -0.160, -0.07, 0.02, 0.12, 0.30, 0.48, 0.62, 0.785)
SHAPE = {"By": (0.905, 0.925, 0.940, 0.950, 0.955, 0.955, 0.955, 0.950, 0.950, 0.948, 0.942, 0.932, 0.920, 0.905), "Bz": (0.150, 0.157, 0.161, 0.163, 0.165, 0.166, 0.167, 0.168, 0.168, 0.167, 0.165, 0.161, 0.156, 0.150),
         "Cy": (0.790, 0.780, 0.795, 0.835, 0.850, 0.835, 0.800, 0.780, 0.775, 0.772, 0.770, 0.772, 0.780, 0.792), "Cz": (0.142, 0.147, 0.149, 0.146, 0.142, 0.147, 0.151, 0.154, 0.154, 0.153, 0.151, 0.149, 0.146, 0.142),
         "Dy": (0.752, 0.744, 0.760, 0.805, 0.820, 0.805, 0.765, 0.744, 0.738, 0.735, 0.734, 0.737, 0.745, 0.756), "Dz": (0.060, 0.060, 0.050, 0.036, 0.030, 0.036, 0.052, 0.064, 0.068, 0.069, 0.069, 0.068, 0.066, 0.064),
         "Ey": (0.800, 0.795, 0.805, 0.835, 0.845, 0.835, 0.810, 0.795, 0.790, 0.786, 0.785, 0.788, 0.795, 0.802), "Ez": (0.042, 0.042, 0.034, 0.022, 0.016, 0.022, 0.036, 0.047, 0.050, 0.051, 0.051, 0.050, 0.048, 0.046)}
BASE = np.array([(0.0, 1.366, 0.153), (0.149, 1.353, 0.152), (0.287, 1.321, 0.148), (0.397, 1.279, 0.145), (0.485, 1.233, 0.142), (0.561, 1.185, 0.140), (0.625, 1.138, 0.138), (0.679, 1.094, 0.138), (0.721, 1.051, 0.140), (0.773, 0.983, 0.149), (0.80, 0.950, 0.156)])


def base(x):
    """The windscreen's lower edge at x: (y, z)."""
    return float(np.interp(abs(x), BASE[:, 0], BASE[:, 1])), float(np.interp(abs(x), BASE[:, 0], BASE[:, 2]))


def at_x(x, name):
    return float(np.interp(x, KX, SHAPE[name]))


def dash_skin():
    cage = []
    for x in KX:
        v = {k: at_x(x, k) for k in SHAPE}
        yb, zb = base(x)
        yb, zb = yb - 0.001, zb - 0.004
        if abs(x) > 0.75:
            yb, zb = 1.000, 0.136
        cage.append([(x, v["Ey"], v["Ez"]), (x, v["Dy"], v["Dz"]), (x, v["Cy"], v["Cz"]), (x, v["By"], v["Bz"]), (x, yb, zb)])
    return loft(cage, [0, 0.016, 0.052, 0.60, 0], 0.012, ABOVE, 7)


SKIN = dash_skin()


BARS = {"4": [[(0.60, 1), (0.80, 1), (0.24, 0.40), (0.0, 0.40)], (0.0, 0.18, 1.0, 0.40), (0.62, 0.0, 0.78, 1.0)],                       # letters from slanted bars, each in a box of one by one
        "5": [(0.03, 0.80, 1.0, 1.0), (0.0, 0.42, 0.15, 1.0), (0.0, 0.42, 1.0, 0.61), (0.86, 0.0, 1.0, 0.61), (0.0, 0.0, 1.0, 0.20)],
        "8": [(0.03, 0.80, 0.97, 1.0), (0.0, 0.0, 0.15, 1.0), (0.85, 0.0, 1.0, 1.0), (0.0, 0.41, 1.0, 0.60), (0.03, 0.0, 0.97, 0.20)],
        "I": [(0.0, 0.0, 1.0, 1.0)], "T": [(0.0, 0.77, 1.0, 1.0), (0.38, 0.0, 0.60, 1.0)], "L": [(0.0, 0.0, 0.21, 1.0), (0.0, 0.0, 1.0, 0.23)],
        "A": [(0.0, 0.0, 0.20, 0.86), (0.06, 0.77, 0.94, 1.0), (0.80, 0.0, 1.0, 0.94), (0.0, 0.26, 1.0, 0.47)]}


def name_plate():
    """458 ITALIA as it stands on the passenger's pad, 13 cm long: wide slanted chromed letters in two lines."""
    parts, slant = [], 0.62
    def line(word, x, y, h, wide, gap):
        for c in word:
            w = wide * (0.24 if c == "I" else 1.0)
            for b in BARS[c]:
                q = np.array(b if isinstance(b, list) else [(b[0], b[1]), (b[2], b[1]), (b[2], b[3]), (b[0], b[3])], float) * (w, h)
                q = np.stack([q[:, 0] + slant * q[:, 1] + x, q[:, 1] + y], 1)
                q = q if area2(q) > 0 else q[::-1]
                parts.append(plate(rounded(q, 0.0004, True, 1), 0.0022, 0.0004, step=0.03, arc=1, mat="C_Silver").move(0, 0, 0.0021))
            x += w + gap
    line("458", -0.0660, -0.0012, 0.0125, 0.0250, 0.0024)
    line("ITALIA", -0.0180, -0.0128, 0.0098, 0.0142, 0.0020)
    return Geo.join(parts)


def dash():
    k, lo, U = 0.0006, 0.002, SKIN.U
    top = SKIN.V - 0.105
    main = rect(0.003, lo, U - 0.003, top - k, 0.004)
    keep = lambda c: c[(c[:, 1] > 0.005) & (c[:, 1] < top - 0.0035) & (c[:, 0] > 0.012) & (c[:, 0] < U - 0.012)]
    # The passenger's pad: a double seam from the middle vent along its lower edge, another one up and over at its right end.
    along = keep(on(SKIN, [(-0.062, 1.330, 0.153), (-0.057, 1.18, 0.161), (-0.052, 1.00, 0.166), (-0.050, 0.86, 0.163), (-0.030, 0.775, 0.140), (0.012, 0.740, 0.104), (0.075, 0.737, 0.094), (0.180, 0.735, 0.092), (0.300, 0.734, 0.092), (0.420, 0.735, 0.092), (0.536, 0.739, 0.091)]))
    end = keep(on(SKIN, [(0.546, 1.150, 0.142), (0.546, 1.08, 0.146), (0.545, 0.93, 0.158), (0.544, 0.790, 0.146), (0.543, 0.745, 0.100), (0.543, 0.742, 0.074), (0.543, 0.770, 0.056)]))
    seams = [along, end]
    hide = SKIN.lifted(pad(main, 0.0016, 0.012), wave(0.0006, 0.17, 1), *[groove(c, 0.0017, 0.0026) for c in seams])
    # A net of a centimetre, not two: between the seam and the edge under it the wide one had room for a single row of tall triangles, which stood there in the light, dark and pale by turns.
    skin_ = panel(hide, main, (), 0.0022, 0.010, 0.010, mat="C_Hide")
    car.add("Cabin_Dash", carve(skin_, DUCTS), 0.024)
    for i, c in enumerate(seams):
        car.add("Cabin_Dash", carve(sewn(skin_, hide, c, 0.0050, 0.0036, 0.00064, 0.0085, seed=i), DUCTS, 1.0))
    car.add("Cabin_Dash", wrapped(name_plate(), hide, *hide.hit(car.eye, (0.440, 0.752, 0.121))), 0.03)
    strip_ = rect(0.003, top + k, U - 0.003, SKIN.V - 0.002, 0.004)
    # The demister's slots, seen four degrees over the strip: 12 mm wide they were six tenths of a rendered pixel high, and on the move a row of black dashes.
    slots = [Hole(rect(a, top + 0.028, b, top + 0.054, 0.004), 0.014, 0.0010, "C_Dark") for a, b in ((U * 0.10, U * 0.36), (U * 0.375, U * 0.625), (U * 0.64, U * 0.90))]
    car.add("Cabin_Dash", panel(SKIN.lifted(wave(0.0004, 0.2, 5)), strip_, slots, 0.0015, 0.010, 0.014, mat="C_Trim"), 0.025)


def even_shade(bake=car._bake):
    """The shade under the pad evened along it, a hand's breadth to either side: worked out from a few rays a point it jumped from one to the next."""
    def evened(made, *how):
        bake(made, *how)
        m = made.get("Cabin_Dash")
        if m is None or "C_Hide" not in m["names"]:
            return
        of = np.zeros(len(m["P"]), int)
        of[m["T"].ravel()] = np.repeat(m["M"], 3)
        P = m["P"]
        mine = np.flatnonzero((of == m["names"].index("C_Hide")) & (P[:, 2] > 0.040) & (P[:, 2] < 0.100) & (P[:, 1] < 0.80))
        q, shade = P[mine] / (0.035, 0.0025, 0.0025), m["O"][mine].copy()
        for some in np.array_split(np.arange(len(mine)), max(1, len(mine) // 400)):
            w = np.exp(-((q[some, None] - q) ** 2).sum(-1))
            m["O"][mine[some]] = w @ shade / w.sum(1)[:, None]
        log(f"  the pad's lower edge: the shade of {len(mine)} points evened")
    return evened


def band():
    """The strip under the black leather: carbon before the passenger, satin grey behind the wheel."""
    xs = (-0.785, -0.66, -0.575, -0.52, -0.36, -0.215, -0.16, -0.07, 0.02, 0.12, 0.30, 0.48, 0.62, 0.785)
    cage = []
    for x in xs:
        z1, y1 = at_x(x, "Ez") + 0.006, at_x(x, "Ey")
        front = at_x(x, "Dy") + float(np.interp(x, (-0.60, -0.52, -0.20, -0.12), (0.022, -0.046, -0.046, 0.022)))
        low = z1 - 0.054
        cage.append([(x, y1 + 0.020, z1 + 0.004), (x, front + 0.006, z1 - 0.002), (x, front, low + 0.012), (x, front + 0.012, low), (x, y1 + 0.020, low - 0.004)])
    skin = loft(cage, [0, 0.012, 0.016, 0.006, 0], 0.012, (0.0, 0.0, 0.03), 6)
    cut = skin.find((-0.030, 0.765, 0.030))[0]
    for a, b, mat, seed in ((0.002, cut - 0.0005, "C_Satin", 3), (cut + 0.0005, skin.U - 0.002, "C_Spoke", 4)):
        car.add("Cabin_Dash", carve(panel(skin.lifted(wave(0.0003, 0.16, seed)), rect(a, 0.002, b, skin.V - 0.002, 0.003), (), 0.0012, 0.004, 0.016, mat=mat), DUCTS), 0.022)


# --- vents, pods --------------------------------------------------------------------------------------------------------------------------------------------------------------
def cut_vent(outline, vanes=6, angle=0.0, depth=0.046, ring=0.0025, tab=None, uprights=4, tiltv=-14.0, seed=0):
    """An air vent of any (convex) outline, in face coordinates: a bright rim, thin vanes lying at `angle` to the level, upright ones behind, a thumb tab with a bright line, dark behind."""
    rng = np.random.default_rng(seed)
    o = evenly(turnd(outline), 0.004, True)
    inner = offset(o, -ring)
    rim_ = np.c_[evenly(offset(o, -ring * 0.45), 0.004, True), np.zeros(len(evenly(offset(o, -ring * 0.45), 0.004, True)))]
    parts = [sweep(rim_, box2(ring, 0.0056, 0.0010, 3), up=(0, 0, 1), closed=True, mat="C_Silver")]
    z = np.linspace(0.0, -depth, 6)
    parts.append(strip(np.stack([np.c_[inner, np.full(len(inner), k)] for k in z])[:, ::-1], True, mat="C_Dark") + sheet2(inner, mat="C_Dark", z=-depth))
    around = offset(o, -ring * 0.80)                                          # the same wall from outside: what stands in the narrow gap round the rim
    parts.append(strip(np.stack([np.c_[around, np.full(len(around), k)] for k in (0.0, -depth * 0.5, -depth)]), True, mat="C_Dark"))
    flange = strip(np.stack([np.c_[around, np.full(len(around), -0.0080)], np.c_[offset(o, 0.0060), np.full(len(around), -0.0100)]]), True, mat="C_Dark")
    a_, b_, c_ = (flange.P[flange.T[:, k]] for k in range(3))
    parts.append(flange if np.cross(b_ - a_, c_ - a_)[:, 2].sum() > 0 else flange.flip())      # and what closes that gap behind, where the pod's edge is thin
    turn = lambda q, a: np.stack([q[:, 0] * math.cos(a) - q[:, 1] * math.sin(a), q[:, 0] * math.sin(a) + q[:, 1] * math.cos(a)], 1)
    a = math.radians(angle)
    r = turn(inner, -a)                                                       # the outline as the vanes see it: level
    def span(poly, y, axis=1):
        p, q = poly, np.roll(poly, -1, 0)
        hit = (p[:, axis] - y) * (q[:, axis] - y) < 0
        t = (y - p[hit, axis]) / (q[hit, axis] - p[hit, axis])
        x = p[hit, 1 - axis] + t * (q[hit, 1 - axis] - p[hit, 1 - axis])
        return (x.min(), x.max()) if len(x) > 1 else None
    lo, hi = r[:, 1].min(), r[:, 1].max()
    chord, mid = 0.0135, -0.0085
    level = []
    for i in range(vanes):
        y = lo + (hi - lo) * (i + 0.5) / vanes
        s = span(r, y)
        if s is None:
            continue
        t = math.radians(tiltv + rng.uniform(-0.8, 0.8))
        sec = box2(chord, 0.0019, 0.0009, 3) @ np.array([[math.cos(t), math.sin(t)], [-math.sin(t), math.cos(t)]])
        level.append(sweep(np.stack([np.linspace(s[0], s[1], 5), np.full(5, y), np.full(5, mid)], 1), sec, up=(0, 1, 0), ends="open", mat="C_Vent"))
        if i == (vanes // 3 if tab is None else tab):
            xm = (s[0] + s[1]) / 2
            level.append(block(0.0240, 0.0062, 0.0050, 0.0016, 0.0009, mat="C_Vent").move(xm, y, mid + chord / 2 - 0.0020) + block(0.0200, 0.0016, 0.0012, 0.0006, 0.0004, mat="C_Silver").move(xm, y, mid + chord / 2 + 0.0026))
    x0, x1 = r[:, 0].min(), r[:, 0].max()
    for i in range(uprights):
        x = x0 + (x1 - x0) * (i + 0.7) / (uprights + 0.4)
        s = span(r, x, 0)
        if s is None:
            continue
        level.append(sweep(np.stack([np.full(3, x), np.linspace(s[1], s[0], 3), np.full(3, mid - 0.0140)], 1), box2(0.0130, 0.0018, 0.0008, 3), up=(1, 0, 0), ends="open", mat="C_Vent").tint(0.8))
    parts.append(Geo.join(level).turn(angle))
    return Geo.join(parts)


TALL = np.array([(-0.0340, 0.0660), (0.0010, 0.0660), (0.0440, -0.0660), (-0.0360, -0.0660)])   # the tall vent right of the instruments: narrow above, its right side slanting out
tall = lambda x=0.0, y=0.0, s=1: turnd(rounded(turnd(TALL * (s, 1)), 0.0135) + (x, y))


SLANT = turnd(rounded(turnd(np.array([(0.0930, -0.0160), (0.1330, 0.0060), (0.1570, -0.0200), (0.1120, -0.0890)])), 0.0100))      # the middle's second one
MIDDLE, LEFT = frame((0.0, 0.7180, 0.0350), tilt(14)), frame((-0.7160, 0.7180, 0.0350), tilt(14))
RIGHT = shifted(frame((0.6250, 0.7260, 0.0750), tilt(14)), yaw=-7)
DUCTS = [(MIDDLE, tall(-0.0930, 0.0400)), (MIDDLE, SLANT), (LEFT, tall(0.0930, 0.0400, -1)), (RIGHT, tall(0.0, 0.0, -1))]


def knurled(r, h, mat="C_Silver", ribs=None):
    """The pods' knob: a knurled bright collar, a black soft cap."""
    g = knob(r, h, ribs if ribs is not None else (30 if r > 0.015 else 16), 0.00035, mark=None, mat=mat, taper=0.98).geo
    return g + lathe(bent([(r * 0.90, h - 0.0010), (r * 0.90, h + 0.0012), (r * 0.80, h + 0.0022), (0.0, h + 0.0018)], [0, 0.0010, 0.002, 0], 4), 56, mat="C_Vent") + lathe(bent([(r + 0.0032, -0.001), (r + 0.0032, 0.0010), (r - 0.0005, 0.0014)], 0.0005, 3), 56, mat="C_Dark")


def middle_pod():
    P_ = MIDDLE
    o = np.array([(-0.1470, 0.1060), (-0.1390, 0.1210), (-0.0830, 0.1210), (-0.0700, 0.0960), (-0.0480, 0.0360), (-0.0150, 0.0080), (0.0600, 0.0045), (0.1330, 0.0185), (0.1705, -0.0200), (0.1190, -0.1040), (0.0700, -0.1260), (0.0080, -0.1270), (-0.0240, -0.1060), (-0.0540, -0.0760), (-0.1000, -0.0680), (-0.1540, -0.0660), (-0.1560, -0.0380), (-0.1510, 0.0200)])
    o = turnd(rounded(turnd(o), [0.026] * 8 + [0.018] * 3 + [0.026] * 7))     # its right end is the small vent with a finger's breadth of trim round it
    v1, v2 = tall(-0.0930, 0.0400), SLANT
    p_ = turnd(rounded(turnd(np.array([(-0.0230, -0.0370), (0.0800, -0.0370), (0.0850, -0.0560), (0.0660, -0.1090), (-0.0030, -0.1110), (-0.0230, -0.0700)])), 0.0100))
    slot = box2(0.0420, 0.0078, 0.0038) + (0.0220, -0.0150)
    body = slab(o, -0.060, 0.0, 0.0060)
    for q, r, deep in ((v1, 0.0035, 0.10), (v2, 0.0035, 0.10), (p_, 0.0012, 0.0022), (slot, 0.0009, 0.010)):
        body = body.cut(slab(q, -deep, 0.05, 0.0002), r)
    g = body.mesh(0.0028, "C_Satin")
    parts = [g, cut_vent(offset(v1, -0.0006), 7, 0.0, tab=2, seed=1).move(-0.0, 0, -0.0016), cut_vent(offset(v2, -0.0006), 6, 27.0, tab=3, uprights=3, seed=2).move(0, 0, -0.0016)]
    parts.append(sheet2(offset(p_, -0.0004), mat="C_Vent", z=-0.0020).split(0.012))
    parts.append(sheet2(offset(slot, 0.0006), mat="C_Dark", z=-0.0088) + lip(p_) + lip(offset(slot, 0.0002), 0.0, 0.0014, 0.0007))
    wheel_ = lathe(bent([(0.0, -0.0022), (0.0140, -0.0022), (0.0152, -0.0010), (0.0152, 0.0010), (0.0140, 0.0022), (0.0, 0.0022)], 0.0006, 3), 60, mat="C_Vent", wobble=lambda a, r, z: r - np.where(r > 0.013, 0.0005 * (0.5 + 0.5 * np.cos(30 * a)), 0))
    parts.append(wheel_.turn(90, (1, 0, 0)).move(0.0220, -0.0150, -0.0130))
    parts.append(sheet2(circle(0.0016, 20, -0.0040, -0.0150), mat="C_White", z=0.0001) + ribbon(circle(0.0017, 20, 0.0480, -0.0150), 0.0005, True, mat="C_White").move(0, 0, 0.0001))
    # MAIN, MENU, BACK; the big knob and the small one.
    row = turnd(rounded(turnd(np.array([(-0.0195, -0.0405), (0.0770, -0.0405), (0.0805, -0.0580), (-0.0195, -0.0580)])), 0.0040))
    for x0, x1, (a, b) in ((-0.0300, 0.0112, ("MAIN", "ON /OFF")), (0.0122, 0.0452, ("MENU", "SETUP")), (0.0462, 0.0900, ("BACK", "VIEW"))):
        q = clip2(clip2(row, (x0, 0), (1, 0)), (x1, 0), (-1, 0))
        q = turnd(np.asarray(q))
        q = q[np.linalg.norm(q - np.roll(q, 1, 0), axis=1) > 2e-4]
        xm = (max(x0, -0.0195) + min(x1, 0.0790)) / 2
        parts.append(plate(q, 0.0050, 0.0007, step=0.006, mat="C_Vent").move(0, 0, 0.0004) + text(a, 0.0032, "arialbd", "C_White").move(xm, -0.0462, 0.0005) + text(b, 0.0022, "arial", "C_White").move(xm, -0.0522, 0.0005))
    parts.append(knurled(0.0205, 0.0170).move(0.0135, -0.0835, -0.0020))
    parts.append(knurled(0.0098, 0.0120).move(0.0600, -0.0790, -0.0020) + text("VOL", 0.0024, "arial", "C_White").move(0.0560, -0.0955, -0.0018))
    for q in ((0.0135, -0.0572 - 0.0012), (0.0390, -0.0835), (0.0135, -0.1085)):
        parts.append(sheet2(circle(0.0010, 3, *q), mat="C_White", z=-0.0018))
    bend = lambda P: P - np.stack([0 * P[:, 0], 0 * P[:, 0], 1.0 * np.clip(P[:, 0] - 0.055, 0, 1) ** 2 + 1.2 * np.clip(-P[:, 1] - 0.055, 0, 1) ** 2 + 0.9 * np.clip(P[:, 1] - 0.045, 0, 1) ** 2], 1)
    car.add("Cabin_Console", Geo.join(parts).map(bend).at(P_))


def left_pod():
    """The driver's left: the same vent turned round, under it the switches for the display."""
    P_ = LEFT
    o = np.array([(0.1470, 0.1060), (0.1390, 0.1210), (0.0830, 0.1210), (0.0700, 0.0960), (0.0460, 0.0380), (0.0100, -0.0040), (-0.0260, -0.0340), (-0.0390, -0.0720), (-0.0240, -0.1060), (0.0160, -0.1230), (0.0700, -0.1180), (0.0960, -0.0880), (0.1160, -0.0700), (0.1540, -0.0660), (0.1560, -0.0380), (0.1510, 0.0200)])
    o = turnd(rounded(turnd(o), 0.026))
    v1 = tall(0.0930, 0.0400, -1)
    p_ = turnd(rounded(turnd(np.array([(-0.0220, -0.0480), (0.0580, -0.0480), (0.0640, -0.0660), (0.0560, -0.1050), (0.0060, -0.1100), (-0.0240, -0.0840)])), 0.0100))
    body = slab(o, -0.060, 0.0, 0.0060).cut(slab(v1, -0.10, 0.05, 0.0002), 0.0035).cut(slab(p_, -0.0022, 0.05, 0.0002), 0.0012)
    parts = [body.mesh(0.0039, "C_Satin"), cut_vent(offset(v1, -0.0006), 7, 0.0, tab=2, seed=5).move(0, 0, -0.0016), sheet2(offset(p_, -0.0004), mat="C_Vent", z=-0.0020).split(0.012), lip(p_)]
    row = turnd(rounded(turnd(np.array([(-0.0190, -0.0510), (0.0550, -0.0510), (0.0590, -0.0650), (-0.0190, -0.0650)])), 0.0036))
    for x0, x1, a in ((-0.0300, 0.0177, "MAIN"), (0.0187, 0.0700, "VDA")):
        q = turnd(np.asarray(clip2(clip2(row, (x0, 0), (1, 0)), (x1, 0), (-1, 0))))
        q = q[np.linalg.norm(q - np.roll(q, 1, 0), axis=1) > 2e-4]
        parts.append(plate(q, 0.0050, 0.0007, step=0.006, mat="C_Vent").move(0, 0, 0.0004) + text(a, 0.0030, "arialbd", "C_White").move((max(x0, -0.019) + min(x1, 0.057)) / 2, -0.0580, 0.0005))
    pad4 = lathe(bent([(0.0165, -0.002), (0.0165, 0.0060), (0.0150, 0.0074), (0.0088, 0.0070)], [0, 0.0014, 0.001, 0], 4), 64, mat="C_Silver") + lathe(bent([(0.0148, 0.0070), (0.0140, 0.0080), (0.0, 0.0086)], [0, 0.003, 0], 4), 64, mat="C_Vent") + text("OK", 0.0030, "arialbd", "C_White").move(0, 0, 0.0087)
    for i in range(4):
        a = math.radians(90 * i)
        t = np.array([(0.0126, 0.0), (0.0108, 0.0013), (0.0108, -0.0013)]) @ np.array([[math.cos(a), math.sin(a)], [-math.sin(a), math.cos(a)]])
        pad4 = pad4 + sheet2(turnd(t), mat="C_White", z=0.0085)
    parts.append(pad4.move(0.0200, -0.0870, -0.0010))
    bend = lambda P: P - np.stack([0 * P[:, 0], 0 * P[:, 0], 1.4 * np.clip(0.045 - P[:, 0], 0, 1) ** 2 + 1.2 * np.clip(-P[:, 1] - 0.055, 0, 1) ** 2 + 0.9 * np.clip(P[:, 1] - 0.045, 0, 1) ** 2], 1)
    car.add("Cabin_Dash", Geo.join(parts).map(bend).at(P_))


def right_pod():
    """The passenger's vent at the dashboard's right end."""
    P_ = RIGHT
    o = turnd(rounded(turnd(np.array([(-0.0220, 0.0850), (0.0480, 0.0830), (0.0600, 0.0560), (0.0600, -0.0740), (0.0420, -0.0900), (-0.0600, -0.0900), (-0.0720, -0.0700), (-0.0520, 0.0000), (-0.0340, 0.0600)])), 0.0200))
    v1 = tall(0.0, 0.0, -1)
    body = slab(o, -0.085, 0.0, 0.0060).cut(slab(v1, -0.10, 0.05, 0.0002), 0.0035)
    parts = [body.mesh(0.0039, "C_Satin"), cut_vent(offset(v1, -0.0006), 7, 0.0, tab=2, seed=6).move(0, 0, -0.0016)]
    parts.append(sheet2(circle(0.0014, 18, -0.0300, -0.0790), mat="C_White", z=0.0001) + ribbon(circle(0.0014, 18, 0.0240, -0.0790), 0.0005, True, mat="C_White").move(0, 0, 0.0001) + block(0.0300, 0.0060, 0.0020, 0.0016, 0.0008, mat="C_Vent").move(-0.003, -0.0790, 0))
    bend = lambda P: P - np.stack([0 * P[:, 0], 0 * P[:, 0], 0.9 * np.clip(P[:, 1] - 0.025, 0, 1) ** 2 + 1.0 * np.clip(-P[:, 1] - 0.05, 0, 1) ** 2], 1)
    car.add("Cabin_Dash", Geo.join(parts).map(bend).at(P_))


# --- the instruments under their hood ----------------------------------------------------------------------------------------------------------------------------------------------
DIAL = (0.0, 0.0080)                                                          # the rev counter's middle on the screens' plane
TUBE = 0.0655
SMALL = 0.92                                                                  # the face as drawn has a radius of 51 mm; in its tube it has 47


def opening():
    half = [(0.0, -0.0600), (0.0600, -0.0603), (0.1200, -0.0600), (0.1530, -0.0565), (0.1690, -0.0440), (0.1670, -0.0200), (0.1565, 0.0150), (0.1455, 0.0380), (0.1300, 0.0500), (0.1050, 0.0545), (0.0820, 0.0585), (0.0650, 0.0660), (0.0470, 0.0750), (0.0240, 0.0820), (0.0, 0.0845)]
    return turnd(spline(np.array(half + [(-x, y) for x, y in half[-2:0:-1]]), 0.005, True))


def on_plane(q, d):
    return F[:3, 3] + q[:, :1] * F[:3, 0] + q[:, 1:2] * F[:3, 1] + np.reshape(d, (-1, 1)) * F[:3, 2]


def lip_depth(y):
    return 0.040 + 0.15 * y


def binnacle():
    o = opening()
    o = np.roll(o, -int(np.argmin(o[:, 1] + np.abs(o[:, 0]) * 3)), 0)
    n = outward(o)
    d = lip_depth(o[:, 1])
    down = np.clip(-n[:, 1], 0, 1) ** 2
    wide = 0.0085 + 0.0015 * down
    rows = [on_plane(o - n * 0.0010, np.full(len(o), 0.0006)), on_plane(o, d - 0.001), on_plane(o + n * wide[:, None], d - 0.0015), on_plane(o + n * (wide + 0.0030)[:, None], d - 0.020), on_plane(o + n * (wide + 0.0045)[:, None], d - 0.135 + 0.055 * down)]
    skin = loft(np.stack(rows, 1), [0, 0.0032, 0.0046, 0.012, 0], 0.008, ABOVE, 6, closed=True).lifted(wave(0.0002, 0.09, 3, None))
    v = skin.rows(1, 0.012)
    car.add("Cabin_Dash", skin.sheet(mat="C_Trim", u=skin.rows(0, 0.012), v=v), 0.024)
    car.add("Cabin_Dash", screens(offset(o, 0.0004)).at(F), 0.022)
    # The tube of the rev counter, its mouth leaning to the driver as the hood's.
    r = TUBE
    lean = lambda P: P + np.stack([0 * P[:, 0], 0 * P[:, 0], 0.16 * P[:, 1] * np.clip(P[:, 2] / 0.045, 0, 1)], 1)
    outer = lathe(bent([(r + 0.0010, -0.001), (r, 0.0360), (r - 0.0004, 0.0425)], 0.004, 3), 96, mat="C_Trim").split(0.016)
    lip = lathe(bent([(r - 0.0004, 0.0425), (r - 0.0008, 0.0445), (r - 0.0022, 0.0450), (r - 0.0032, 0.0436)], 0.0007, 4), 96, mat="C_Satin")
    inner = lathe(bent([(r - 0.0032, 0.0437), (0.0520, 0.0160), (0.0490, 0.0140), (0.0479, 0.0128), (0.0471, 0.0100)], [0, 0.004, 0.001, 0.0008, 0], 4), 96, mat="C_Trim").split(0.016)
    car.add("Cabin_Dash", (outer + lip + inner).map(lean).at(shifted(F, *DIAL)), 0.022)
    car.add("Cabin_Dash", dial().map(lambda P: P * SMALL).at(shifted(F, *DIAL, 0.0112)), 0.022)


def surround():
    """The leather round the hood: from the tube's shoulder over the wing down to the dashboard's edge on either side, sewn along its middle; between them the hood's own black top."""
    o = opening()
    n = outward(o)
    half = (o[:, 0] > 0.036) & (o[:, 1] > -0.0400) | (o[:, 0] > 0.160)
    i = np.flatnonzero(half)
    q, m = o[i], n[i]
    order = np.argsort(np.arctan2(q[:, 1] + 0.02, q[:, 0]))
    q, m = q[order], m[order]                                                 # from the lower corner up and in to the tube
    q = np.vstack([[0.1705, -0.0560], [0.1735, -0.0480], q[q[:, 1] > -0.043]])
    m = np.vstack([[0.95, -0.30], [0.99, -0.12], m[len(m) - len(q) + 2:]])
    p = evenly(q, 0.008)
    t = lengths(q)
    m = unit(np.stack([np.interp(np.linspace(0, t[-1], len(p)), t, m[:, k]) for k in (0, 1)], 1))
    f = np.linspace(0, 1, len(p))
    full = np.clip(np.minimum(f / 0.10, (1 - f) / 0.22), 0, 1)
    full = 0.30 + 0.70 * full * full * (3 - 2 * full)
    d = lip_depth(p[:, 1])
    a = 0.0125
    rows = [on_plane(p + m * (a - 0.0035), d - 0.034), on_plane(p + m * (a - 0.0010), d - 0.0135), on_plane(p + m * (a + 0.0150 * full)[:, None], d - 0.0125 - 0.004 * full), on_plane(p + m * (a + 0.0265 * full)[:, None], d - 0.050), on_plane(p + m * (a + 0.0180 * full)[:, None], d - 0.150)]
    skin = loft(np.stack(rows, 1), [0, 0.006, 0.014, 0.05, 0], 0.010, F[:3, 3] + (0, -0.3, 0.6), 6)
    mid = np.array([skin.find(z) for z in on_plane(p + m * (a + 0.0190 * full)[:, None], d - 0.024)])
    mid = spline(mid[2:-3:3], 0.008)
    border_ = rect(0.001, 0.001, skin.U - 0.001, skin.V - 0.001, 0.004)
    hide = skin.lifted(groove(mid, 0.0015, 0.0024), wave(0.0004, 0.10, 8))
    g = panel(hide, border_, (), 0.0014, 0.003, 0.011, mat="C_Hide")
    g = g + sewn(g, hide, mid, 0.0062, 0.0046, 0.00068, 0.0080, seed=31)
    turn = np.linalg.inv(F)
    local = g.at(turn)
    car.add("Cabin_Dash", (local + local.mirror(0).shift_uv(0.12, 0.07)).at(F), 0.022)


YELLOW, INK, WHITE, DIM, RED, GREEN, ORANGE = "#f4b90a", "#4b3d14", "#eef1f4", "#8d949b", "#d3190f", "#39c46a", "#ff7a18"
REVS = lambda v: 180.0 + 27.0 * np.asarray(v, float)


def dial():
    """The rev counter: yellow, its numbers from 0 below round to 10 on the right, the gear in a dark shield."""
    d = Picture(car, "dial", 0.1050, 0.1050, 4096, "#0b0b0c", 0.24, 0.002)
    d.disc(0, 0, 0.0446, YELLOW)
    d.arc(0, 0, 0.0449, 0, 360, 0.0004, "#c9ccd0")
    d.ticks(0, 0, 0.0474, 0.0503, REVS(np.arange(0, 10.01, 0.1)), 0.00042, WHITE).ticks(0, 0, 0.0462, 0.0503, REVS(np.arange(0, 10.01, 0.5)), 0.00060, WHITE).ticks(0, 0, 0.0424, 0.0503, REVS(np.arange(0, 10.01, 1.0)), 0.00085, "#f4f4f4")
    d.ticks(0, 0, 0.0424, 0.0446, REVS(np.arange(0, 10.01, 1.0)), 0.00100, "#141414")
    d.arc(0, 0, 0.0436, REVS(9.0), REVS(10.0), 0.0019, RED)
    for v in range(11):
        a = math.radians(float(REVS(v)))
        d.words(str(v), 0.0362 * math.sin(a), 0.0362 * math.cos(a), 0.0068, INK if v < 9 else RED, "bahnschrift", squeeze=1.28)
    for v in (7.5, 8.5, 9.5):
        a = math.radians(float(REVS(v)))
        d.words(f"{int(v * 1000)}", 0.0392 * math.sin(a), 0.0392 * math.cos(a), 0.0017, INK if v < 9 else RED, "bahnschrift", turn=math.degrees(a) % 360 if v < 9 else math.degrees(a) % 360 - 90, squeeze=1.15)
    d.arc(0, 0, 0.0288, REVS(0), REVS(9.0), 0.00045, "#8d7420").arc(0, 0, 0.0262, REVS(0), REVS(9.0), 0.00030, "#8d7420")
    d.ticks(0, 0, 0.0262, 0.0288, REVS(np.arange(0, 9.01, 0.25)), 0.00026, "#8d7420")
    d.words("RPM", 0.0172, 0.0052, 0.0025, INK, "bahnschrift", squeeze=1.25).words("x 1000", 0.0172, 0.0018, 0.0018, INK, "bahnschrift", squeeze=1.2)
    for limb in horse(0.0125, -0.0165, 0.0020):
        d.shape(limb, "#3a2f10")
    shield = rounded(np.array([(0.0070, -0.0050), (0.0335, -0.0050), (0.0320, -0.0195), (0.0215, -0.0285), (0.0095, -0.0220)]), 0.0022)
    d.shape(offset(turnd(shield), 0.0006), "#c9a23a").shape(shield, "#17120f")
    d.disc(0, 0, 0.0070, "#c79a10")
    d.done(lit=0.85)
    return d.face(circle(0.0512, 120))


SPEED = swing(0, 340, -135, 135)


def screens(outline):
    """The two displays behind one black glass: the car's state on the left, the speed on the right; the lamps over them."""
    d = Picture(car, "screens", 0.3600, 0.1700, 4096, "#070708", 0.17, 0.002)
    L, R, y0, y1 = (-0.1570, -0.0620), (0.0620, 0.1570), -0.0480, 0.0170
    for x0, x1 in (L, R):
        d.shape([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], "#0c1118", soft=0.0006)
        d.shape([(x0, y1 - 0.0070), (x1, y1 - 0.0070), (x1, y1), (x0, y1)], "#c9ced4")
        d.shape([(x0, y0), (x1, y0), (x1, y0 + 0.0085), (x0, y0 + 0.0085)], "#030304").line([(x0, y0 + 0.0085), (x1, y0 + 0.0085)], 0.00025, "#4a5560")
    d.words("21\u00b0C", -0.0900, y1 - 0.0035, 0.0032, "#10151b", "bahnschrift", squeeze=1.15)
    d.words("km/h", 0.1450, y1 - 0.0035, 0.0030, "#10151b", "bahnschrift", squeeze=1.15).words("SPORT", 0.0800, y1 - 0.0035, 0.0030, "#10151b", "bahnschrift", squeeze=1.15)
    # Left: water, oil's warmth and pressure, fuel: four small round scales.
    for (x, y), name, sign, marks, hot in zip(MINI, ("\u00b0C", "\u00b0C", "bar", ""), ("temp", "oil", "oil", "fuel"), (("50", "130"), ("50", "150"), ("0", "10"), ("0", "1")), (True, True, False, False)):
        d.arc(x, y, 0.0112, -120, 120, 0.0016, "#25303a").arc(x, y, 0.0112, -120, -60 if not hot else 60, 0.0016, "#8b2a1e" if not hot else "#5f7f94")
        if hot:
            d.arc(x, y, 0.0112, 84, 120, 0.0016, "#c02a1c")
        else:
            d.arc(x, y, 0.0112, -84, 120, 0.0016, "#5f7f94")
        d.ticks(x, y, 0.0098, 0.0121, np.linspace(-120, 120, 5), 0.00035, WHITE)
        d.icon(sign, x, y - 0.0050, 0.0048, WHITE).words(name, x, y - 0.0098, 0.0015, DIM, "bahnschrift")
        d.words(marks[0], x - 0.0125, y - 0.0085, 0.0016, DIM, "bahnschrift").words(marks[1], x + 0.0125, y - 0.0085, 0.0016, DIM, "bahnschrift")
    # Right: the speedometer.
    x, y = SPEEDO
    d.disc(x, y, 0.0230, "#030304")                                       # as black as the ground of the game's figure, which lies on it
    d.arc(x, y, 0.0258, -135, 135, 0.0005, "#c3cad1")
    d.ticks(x, y, 0.0233, 0.0258, [SPEED(v) if callable(SPEED) else 0 for v in range(0, 341, 20)], 0.00055, WHITE).ticks(x, y, 0.0244, 0.0258, [SPEED(v) for v in range(0, 341, 10)], 0.00032, DIM)
    for v in range(0, 341, 80):
        a = math.radians(float(SPEED(v)))
        d.words(str(v), x + 0.0189 * math.sin(a), y + 0.0189 * math.cos(a), 0.0037, WHITE, "bahnschrift", squeeze=0.95)
    d.words("km", 0.1510, y0 + 0.0042, 0.0020, DIM, "bahnschrift").words("km/h", x, y - 0.0106, 0.0019, DIM, "bahnschrift")
    for i, sign in enumerate(("belt", "battery", "brake", "oil", "park")):
        d.icon(sign, -0.1320 + i * 0.0130, 0.0310, 0.0062, "#1d1715")
        d.icon(("beam", "fog", "lamp", "temp", "lock")[i], 0.0800 + i * 0.0130, 0.0310, 0.0062, "#1d1715")
    d.done(lit=0.9)
    return d.face(outline)


MINI = ((-0.1235, -0.0035), (-0.0905, -0.0035), (-0.1235, -0.0275), (-0.0905, -0.0275))
SPEEDO = (0.1090, -0.0162)


def gauges():
    """What moves on the dials."""
    D = shifted(F, *DIAL, 0.0112)
    n = needle(0.0405, tail=0.0130, width=0.0030, tip=0.0011, hub=0.0056, hub_h=0.0042, lift=0.0030, mat="C_Needle", hub_mat="C_Dark")
    # Red all over: the white line along it (until 0.98) was thinner than a pixel and stood on the red as a row of pink specks.
    car.needle("rpm", D, n.scale(SMALL), [[0, float(REVS(0))], [10, float(REVS(10))]])
    small = lambda r, w, mat: (sheet2(np.array([(-w, 0.0), (w, 0.0), (w * 0.5, r), (-w * 0.5, r)]), mat=mat, z=0.0008) + sheet2(circle(w * 1.9, 20), mat=mat, z=0.0009)).aged(0, 0)
    x, y = SPEEDO
    hand = (sheet2(np.array([(-0.00075, 0.0166), (0.00075, 0.0166), (0.0005, 0.0250), (-0.0005, 0.0250)]), mat="C_Needle", z=0.0008)).aged(0, 0)
    car.needle("speed_kmh", shifted(F, x, y), hand, [[0, -135.0], [340, 135.0]])
    for (gx, gy), name, low, high in zip(MINI, ("water", "oil_temp", "oil_pressure", "fuel"), (50, 50, 0, 0), (130, 150, 10, 1)):
        car.needle(name, shifted(F, gx, gy), small(0.0105, 0.00055, "C_White"), [[low, -120.0], [high, 120.0]])
    car.live("speed", shifted(F, x, y + 0.0004, 0.0006), 0.0300, 0.0150, "white")                                    # 17 mm wide it was 12 x 9 pixels: nobody could read it while driving
    car.live("gear", shifted(D, 0.0208 * SMALL, -0.0150 * SMALL, 0.0006), 0.0128, 0.0128, "amber")
    car.live("odo", shifted(F, 0.1300, -0.0437, 0.0006), 0.0300, 0.0043, "white")
    car.live("clock", shifted(F, -0.1230, 0.0170 - 0.0035, 0.0006), 0.0150, 0.0050)


def column():
    o = turnd(rounded(turnd(np.array([(-0.052, -0.055), (0.052, -0.055), (0.062, -0.006), (0.046, 0.034), (-0.046, 0.034), (-0.062, -0.006)])), [0.018, 0.018, 0.03, 0.020, 0.020, 0.03]))
    body = plate(o, 0.215, 0.007, (), 0.014, arc=5, mat="C_Hide").move(0, 0, -0.056)
    car.add("Cabin_Dash", (body + paddles()).at(W), 0.022)
    key = lock(0.0150, ring="C_Silver", mat="C_Trim", key=True, turn=20)
    f = frame((X + 0.090, 0.660, -0.045), unit((0.42, -0.86, 0.10)))
    boss = lathe(bent([(0.0270, -0.060), (0.0262, -0.002), (0.0225, 0.0010), (0.0160, 0.0002)], [0, 0.004, 0.006, 0], 5), 64, mat="C_Hide")
    car.add("Cabin_Dash", boss.at(f) + key.at(shifted(f, z=0.0006)), 0.022)


# --- the lower dashboard, tan ---------------------------------------------------------------------------------------------------------------------------------------------------
def lower_dash():
    xs = (-0.785, -0.70, -0.60, -0.52, -0.36, -0.215, -0.16, -0.08, 0.0, 0.08, 0.20, 0.36, 0.52, 0.62, 0.70, 0.785)
    cage = []
    for x in xs:
        a = abs(x)
        zt, y1 = at_x(x, "Ez") - 0.050, at_x(x, "Ey")
        front = at_x(x, "Dy") + float(np.interp(x, (-0.60, -0.52, -0.20, -0.12), (0.000, -0.050, -0.050, 0.000)))
        out = float(np.interp(a, (0, 0.10, 0.25, 0.45, 0.62, 0.785), (0.000, 0.006, 0.022, 0.024, 0.016, 0.006)))
        deep = float(np.interp(a, (0, 0.10, 0.25, 0.45, 0.62, 0.785), (0.150, 0.155, 0.165, 0.170, 0.190, 0.230)))
        cage.append([(x, front + 0.130, zt - deep * 1.10), (x, front + 0.034, zt - deep), (x, front - out * 0.9, zt - deep * 0.52), (x, front - out, zt - 0.018), (x, front + 0.006, zt - 0.001), (x, y1 + 0.020, zt + 0.004)])
    skin = loft(cage, [0, 0.035, 0.070, 0.020, 0.012, 0], 0.012, (0, 0, -0.1), 6)
    low_v, top_v = 0.002, skin.V - 0.002
    cut = [skin.find((x, 0.74, -0.06))[0] for x in (-0.192, 0.192, 0.585)]
    edges_ = [0.002] + cut + [skin.U - 0.002]
    # A double seam just under the upper edge.
    seam = np.array([skin.find((x, at_x(x, "Dy"), at_x(x, "Ez") - 0.076)) for x in np.linspace(-0.755, 0.755, 40)])
    seam = spline(seam, 0.010)
    car.add("Cabin_Dash", carve(backing(skin, 0.010, skin.V - 0.030), DUCTS), 0.03)
    for i, (a, b) in enumerate(zip(edges_[:-1], edges_[1:])):
        a_, b_ = a + (0.0007 if i else 0), b - (0.0007 if i < len(cut) else 0)
        o = rect(a_, low_v, b_, top_v, 0.004)
        run = seam[(seam[:, 0] > a_ + 0.012) & (seam[:, 0] < b_ - 0.012)]
        if i == 1:                                                            # in the middle the seam runs in an arch round the pill with the air's switches
            arch = np.array([(-0.1680, -0.024), (-0.1690, 0.012), (-0.1560, 0.041), (-0.1240, 0.057), (-0.06, 0.0590), (0.0, 0.0595), (0.06, 0.0590), (0.1240, 0.057), (0.1560, 0.041), (0.1690, 0.012), (0.1680, -0.024)])
            q3 = PILL[:3, 3] + arch[:, :1] * PILL[:3, 0] + arch[:, 1:] * PILL[:3, 1]
            hits = [skin.hit(q + PILL[:3, 2] * 0.10, q - PILL[:3, 2] * 0.10) for q in q3]
            log("  the arch over the pill: " + " ".join("-" if h is None else f"{h[0]:.3f},{h[1]:.3f}" for h in hits) + f"; the panel {a_:.3f} to {b_:.3f}, 0 to {skin.V:.3f}")
            run = spline(np.array([h for h in hits if h is not None and a_ + 0.008 < h[0] < b_ - 0.008 and 0.006 < h[1] < skin.V - 0.006]), 0.010)
        hide = skin.lifted(pad(o, 0.0018, 0.011), groove(run, 0.0017, 0.0026), wave(0.0006, 0.16, 21 + i))
        holes, things = [], None
        if i == 0:                                                            # the mirrors' switch and the lamps' on an oval of their own
            c = [skin.find((x, 0.74, -0.105)) for x in (-0.688, -0.628)]
            holes, things = fit(hide, [(knob_mirror(), *c[0]), (knob_light(), *c[1])])
        g = panel(hide, o, holes, 0.0022, 0.010, 0.022, mat="C_Tan")
        thread_ = carve(sewn(g, hide, run, 0.0074, 0.0054, 0.00070, 0.0085, seed=40 + i), DUCTS, 1.0)
        g = carve(g, DUCTS)
        car.add("Cabin_Dash", (g + things if things is not None else g) + thread_, 0.022)


def collar():
    return lathe(bent([(0.0225, -0.002), (0.0225, 0.0030), (0.0205, 0.0046), (0.0150, 0.0040), (0.0142, 0.0010)], [0, 0.0012, 0.0012, 0.0010, 0], 4), 72, mat="C_Vent")


def knob_mirror():
    say = icon("left", 0.0030, "C_White").move(-0.0120, 0.0135, 0.0047) + icon("right", 0.0030, "C_White").move(0.0120, 0.0135, 0.0047) + sheet2(circle(0.0008, 14, 0, 0.0180), mat="C_White", z=0.0047)
    return Fitting(collar() + knurled(0.0112, 0.0105).move(0, 0, 0.0015) + say, Hole(circle(0.0215, 56), 0.006, 0.0006))


def knob_light():
    say = text("AUTO", 0.0022, "arialbd", "C_White").move(0, 0.0180, 0.0047) + text("0", 0.0026, "arialbd", "C_White").move(0.0120, 0.0135, 0.0047) + icon("lamp", 0.0036, "C_White").move(0.0178, 0.0050, 0.0047) + icon("beam", 0.0036, "C_White").move(0.0180, -0.0050, 0.0047)
    k = lathe(bent([(0.0142, 0.0010), (0.0140, 0.0110), (0.0128, 0.0126), (0.0, 0.0130)], [0, 0.0012, 0.002, 0], 4), 64, mat="C_Vent") + lathe(bent([(0.0147, 0.0086), (0.0147, 0.0112), (0.0138, 0.0122)], 0.0005, 3), 64, mat="C_Silver")
    return Fitting(collar() + k + icon("fog", 0.0050, "C_White").move(0, -0.004, 0.0131) + ribbon(np.array([(0, 0.0045), (0, 0.0105)]), 0.0009, mat="C_White").move(0, 0, 0.0131) + say, Hole(circle(0.0215, 56), 0.006, 0.0006))


PILL = frame((0.0, 0.7060, -0.1330), tilt(30))


def climate():
    """The black pill with the air's switches under the middle pod."""
    f = PILL
    o = turnd(rounded(turnd(np.array([(-0.150, 0.0220), (-0.110, 0.0400), (0.110, 0.0400), (0.150, 0.0220), (0.142, -0.0220), (0.108, -0.0400), (-0.108, -0.0400), (-0.142, -0.0220)])), 0.0260))
    P = Plane(f, [wave(0.0002, 0.1, 4)])
    def temp(r=0.0245):
        say = []
        for i, v in enumerate(("16", "20", "22", "24", "28")):
            a = math.radians(-72 + 36 * i)
            say.append(text(v, 0.0036, "arialbd", "C_White").move(0.0168 * math.sin(a), 0.0168 * math.cos(a) - 0.001, 0.0142))
        g = lathe(bent([(r, -0.002), (r, 0.0110), (r - 0.0022, 0.0140), (r - 0.0040, 0.0140)], [0, 0.0014, 0.0012, 0], 3), 72, mat="C_Silver") + lathe(bent([(r - 0.0040, 0.0141), (0.0, 0.0141)], 0.0, 1), 64, mat="C_Vent")
        half = clip2(circle(r - 0.0060, 48), (0, -0.0040), (0, -1))
        return Fitting(g + plate(turnd(np.asarray(half)), 0.003, 0.0006, step=0.006, mat="C_Vent").move(0, 0, 0.0156) + text("AUTO", 0.0030, "arialbd", "C_White").move(0, -0.0110, 0.0157) + Geo.join(say), Hole(circle(r + 0.0006, 64), 0.004, 0.0005))
    def small(marks):
        ring = lathe(bent([(0.0162, 0.0), (0.0162, 0.0008), (0.0156, 0.0010)], 0.0003, 2), 56, mat="C_Gloss")
        say = Geo.join([icon(s, 0.0034, "C_White").move(0.0135 * math.sin(math.radians(a)), 0.0135 * math.cos(math.radians(a)), 0.0002) for s, a in marks])
        return Fitting(ring + knurled(0.0088, 0.0125, ribs=0).move(0, 0, 0.0008) + say, None)
    dots = [sheet2(circle(0.0007 + 0.00022 * i, 12, 0.0135 * math.sin(math.radians(-90 + 30 * i)), 0.0135 * math.cos(math.radians(-90 + 30 * i))), mat="C_White", z=0.0002) for i in range(7)]
    fan = Fitting(knurled(0.0088, 0.0125, ribs=0).move(0, 0, 0.0008) + Geo.join(dots), None)
    key = lambda s, w=0.0190: button(w, 0.0135, 0.0014, 0.0016, 0.0006, mat="C_Vent", legend=icon(s, 0.0060, "C_White") if s != "MONO" else text("MONO", 0.0028, "arial", "C_White"))
    placed = [(temp(), -0.1080, 0.0020), (temp(), 0.1080, 0.0020), (small((("up", 0), ("right", 60), ("left", -60))), -0.0430, -0.0140), (small((("up", 0), ("right", 60), ("left", -60))), 0.0430, -0.0140), (fan, 0.0, 0.0120),
              (key("snow"), -0.0580, 0.0205), (key("MONO"), -0.0360, 0.0205), (key("rear"), 0.0360, 0.0205), (key("screen"), 0.0580, 0.0205), (key("recirc", 0.0230), 0.0, -0.0200)]
    holes, things = fit(P, placed)
    car.add("Cabin_Console", panel(P, o, holes, 0.0060, 0.050, 0.010, mat="C_Vent") + things, 0.022)


# --- pillars, header, roof, the windscreen's border, the mirror -----------------------------------------------------------------------------------------------------------------
def pillars():
    ok = ~np.isnan(EDGE.S[:, 0]) & (EDGE.y <= 0.71) | (EDGE.y > 0.71) & (EDGE.y <= 1.0)
    y, sa, we = EDGE.y[ok], EDGE.S[ok].copy(), EDGE.W[ok].copy()
    # Before the side window stands the mirror's black corner: there the trim runs straight on to the dashboard.
    low, know = y > 0.71, (y < 0.71) & (y > 0.44)
    k = np.polyfit(y[know], sa[know], 2)
    sa[low] = np.stack([np.polyval(k[:, 0], y[low]), np.polyval(k[:, 1], y[low])], 1)
    # Behind the windscreen's corner the scan knows no inner edge: the rail goes over from the pillar's width to the roof's.
    back = y < 0.445
    f = np.clip((0.46 - y[back]) / 0.26, 0, 1)[:, None]
    we[back] = sa[back] + unit((1 - f) * (0.89, 0.455) + f * (0.80, 0.60)) * (0.110 * (1 - f) + 0.080 * f)
    t, wide = unit(we - sa), np.linalg.norm(we - sa, axis=1)
    sa = we - t * np.clip(wide, 0.060, 0.112)[:, None]
    sa, we = even_out(y, sa), even_out(y, we)
    skin, door_, _ = pillar_trim(y, sa, we, 0.026, 0.010, 0.022)
    trim = skin.lifted(wave(0.0005, 0.16, 6)).sheet(0.012, "C_Nap")
    rubber = pipe(spline(door_ + (0.004, 0, 0.0005), 0.012), 0.0062, 10, mat="C_Rubber")
    dark = shade(skin, 0.0015)
    car.add("Cabin_Roof", trim + mirrored(trim) + rubber + mirrored(rubber), 0.022)
    car.add("Cabin_Shade", dark + mirrored(dark), 0.12)
    ahead = (EDGE.y > 0.455) & (EDGE.y <= 1.0)
    b = border(car, glass_edge(EDGE.y[ahead], EDGE.W[ahead]), (1, 0.0, 0), 0.018)
    car.add("Cabin_Roof", b + b.mirror(0).shift_uv(0.1, 0.2), 0.03)


def quarter():
    """Between the door's window and the small one behind it the old body has nothing but a seal: the pillar's trim there, from the belt to the roof's rail."""
    g = []
    for z_, y_, gap in ((np.linspace(0.170, 0.505, 18), np.linspace(-0.244, -0.454, 11), 0.012), (np.linspace(0.450, 0.512, 6), np.linspace(-0.175, -0.300, 8), 0.010)):      # the second: the window's upper rear corner
        G = np.stack(np.meshgrid(z_, y_, indexing="ij"), -1)
        s_ = car.shell.lining(np.concatenate([np.full(G.shape[:2] + (1,), 0.20), G[..., 1:], G[..., :1]], -1), (1, 0, 0), gap, "all", 0.75, 8, toward=(0, -0.35, 0.35))
        g.append(s_.sheet(mat="C_Nap", u=np.linspace(0, s_.U, 13), v=np.linspace(0, s_.V, 9)))
    g = Geo.join(g)
    yy, zz = np.linspace(-0.235, -0.445, 5), np.linspace(-0.340, 0.250, 9)      # and the door's post under it, dark
    jamb = strip(np.array([[(0.812, y, z) for z in zz] for y in yy]), mat="C_Trim")
    a_, b_, c_ = (jamb.P[jamb.T[:, k]] for k in range(3))
    jamb = jamb if np.cross(b_ - a_, c_ - a_)[:, 0].sum() < 0 else jamb.flip()
    car.add("Cabin_Cover", g + mirrored(g) + jamb + mirrored(jamb), 0.12)


HEAD = np.array([(0.0, 0.482), (0.10, 0.478), (0.20, 0.470), (0.30, 0.459), (0.40, 0.444), (0.50, 0.432), (0.56, 0.428)])


def roof():
    lining_ = roof_lining(car, 0.500, -0.44, 0.34)
    o = rect(0.002, 0.002, lining_.U - 0.002, lining_.V - 0.002, 0.004)
    car.add("Cabin_Roof", panel(lining_.lifted(wave(0.0006, 0.2, 12)), o, (), 0.0015, 0.004, 0.022, mat="C_Nap"), 0.03)
    slim_header(car, HEAD, 0.578, mat="C_Nap")


def base_border():
    line = np.array([(x, base(x)[0] - 0.004, 0.14) for x in np.linspace(-0.735, 0.735, 60)])
    n = np.stack([-np.gradient(line[:, 1]), np.gradient(line[:, 0]), np.zeros(len(line))], 1)
    car.add("Cabin_Dash", border(car, line, -unit(n), 0.036), 0.03)


def rear_mirror():
    at = np.array([0.0, 0.505, 0.4200])
    M = frame(at, unit(car.eye - at) + unit((0, -1, 0.0)))
    foot = np.array([0.0, 0.553, 0.0])
    foot[2] = car.shell.glass_over(foot[0], foot[1], 0.1) - 0.0010
    shape = rounded([(-0.112, -0.0290), (-0.088, -0.0360), (0.088, -0.0360), (0.112, -0.0290), (0.1240, 0.0200), (0.106, 0.0345), (-0.106, 0.0345), (-0.1240, 0.0200)], [0.016, 0.03, 0.03, 0.016, 0.014, 0.02, 0.02, 0.014])
    q = into(M, foot + (0, -0.006, -0.012))
    body, glass = mirror(shape, 0.032, 0.0042, 0.0014, [(0.0, 0.004, -0.030), tuple(np.array([0.0, 0.004, -0.030]) * 0.5 + q * 0.5 + (0, 0, -0.004)), tuple(q)], 0.0075, 0.0105, mat="C_Vent")
    slope = np.array([0, 0.02, car.shell.glass_over(0, foot[1] + 0.02, 0.1) - car.shell.glass_over(0, foot[1], 0.1)])
    down = unit(np.cross(unit(slope), (1, 0, 0)))
    down = down if down[2] < 0 else -down
    shoe = taper(box2(0.062, 0.070, 0.012, 5), box2(0.034, 0.036, 0.010, 5), 0.030, 0.004, mat="C_Vent").at(frame(foot, down, -unit(slope)))
    lamp = lathe(bent([(0.0022, 0.0), (0.0022, 0.0006), (0, 0.0006)], 0.0004, 3), 20, mat="C_Dark").move(0.0, -0.0332, 0.0010)
    car.add("Cabin_Mirror", (body + lamp).at(M) + shoe, 0.022)
    car.glass(shifted(M, z=0.0002), glass)


# --- floor, footwells, the wall behind the seats ---------------------------------------------------------------------------------------------------------------------------------
def tub():
    cage = []
    for y, z, lift in ((1.02, -0.02, 0), (0.955, -0.18, 0), (0.915, -0.330, 1), (0.860, -0.425, 1), (0.70, -0.440, 1), (0.30, -0.440, 1), (-0.16, -0.434, 1), (-0.235, -0.40, 0.8), (-0.285, -0.20, 0), (-0.330, 0.08, 0), (-0.375, 0.235, 0), (-0.50, 0.262, 0)):
        side = -0.300 if lift else z
        cage.append([(x, y, max(z, side) if abs(x) > 0.71 else z) for x in (-0.800, -0.722, -0.696, 0.696, 0.722, 0.800)])
    skin = loft(cage, [0, 0.02, 0.05, 0.05, 0.02, 0], 0.02, (0, 0.3, 0.3), 5)
    car.add("Cabin_Floor", skin.lifted(wave(0.0014, 0.22, 3)).sheet(0.045, "C_Carpet", u=skin.rows(0, 0.07, 18.0), v=skin.rows(1, 0.06, 15.0)), 0.06)
    for s in (-1, 1):
        o = rounded([(-0.205, -0.27), (0.195, -0.27), (0.205, 0.15), (0.150, 0.24), (-0.190, 0.24)], [0.05, 0.05, 0.04, 0.06, 0.05])
        P = Plane(frame((s * 0.385, 0.545, -0.4310), (0, 0, 1), (0, 1, 0)), [wave(0.0012, 0.15, 9)])
        car.add("Cabin_Floor", panel(P, o, (), 0.002, 0.006, 0.05, mat="C_Carpet").tint(0.9) + pipe(P.at(evenly(o, 0.012, True), 0.0006), 0.0024, 8, closed=True, mat="C_Hide"), 0.06)
    for x, w, h, z in ((X + 0.115, 0.052, 0.150, -0.300), (X - 0.030, 0.082, 0.072, -0.262)):      # drilled aluminium pedals
        o = box2(w, h, 0.010)
        holes = [Hole(circle(0.0042, 10, xx, yy), 0.003, 0.0006, "C_Dark") for yy in np.arange(-h / 2 + 0.013, h / 2 - 0.008, 0.0150) for xx in np.arange(-w / 2 + 0.012, w / 2 - 0.008, 0.0145)]
        f = frame((x, 0.800, z), unit((0, -1, 0.42)), (0, 0, 1))
        car.add("Cabin_Floor", plate(o, 0.006, 0.0012, holes, 0.02, mat="C_Silver").at(f) + sweep(np.array([(x, 0.806, z + 0.02), (x, 0.88, z + 0.13), (x, 0.90, z + 0.26)]), box2(0.012, 0.022, 0.003), up=(0, -1, 0.3), mat="C_Trim"), 0.06)


# --- the tunnel ------------------------------------------------------------------------------------------------------------------------------------------------------------------
def tunnel():
    """Low between the seats: tan leather, on it a carbon tongue with three round buttons, the red hazard switch, the windows' switches, behind it the armrest."""
    rows_ = ((0.905, -0.330, 0.088), (0.800, -0.310, 0.088), (0.690, -0.296, 0.088), (0.560, -0.278, 0.087), (0.470, -0.258, 0.086), (0.405, -0.236, 0.085), (0.300, -0.206, 0.084), (0.225, -0.186, 0.083), (0.120, -0.160, 0.082), (0.000, -0.140, 0.081), (-0.110, -0.134, 0.080), (-0.200, -0.134, 0.078))
    top = lambda y: float(np.interp(-y, [-r[0] for r in rows_], [r[1] for r in rows_]))
    cage = [[(-w - 0.034, y, -0.445), (-w - 0.014, y, z - 0.050), (-w, y, z), (w, y, z), (w + 0.014, y, z - 0.050), (w + 0.034, y, -0.445)] for y, z, w in rows_]
    skin = loft(cage, [0, 0.030, 0.018, 0.018, 0.030, 0], 0.012, ABOVE, 6).lifted(wave(0.0006, 0.18, 14))
    at = lambda x, y: skin.find((x, y, top(y)))
    vc = [skin.find((x, 0.30, top(0.30)))[1] for x in (-0.080, 0.080)]
    v0, v1 = min(vc), max(vc)
    lines = [np.array([(0.02, v), (skin.U - 0.02, v)]) for v in (v0 - 0.003, v1 + 0.003)]
    hide = skin.lifted(*[groove(c_, 0.0017, 0.0026) for c_ in lines])
    ua = sorted(skin.find((0, y, top(y)))[0] for y in (0.135, -0.195))
    rest = rect(ua[0], v0 + 0.006, ua[1], v1 - 0.006, 0.030, 8)
    over = panel(hide, rect(0.003, 0.003, skin.U - 0.003, skin.V - 0.003, 0.006), [Hole(offset(rest, 0.0008), 0.010, 0.0020)], 0.002, 0.006, 0.022, mat="C_Tan")
    car.add("Cabin_Console", over, 0.022)
    soft = skin.lifted(pad(rest, 0.012, 0.035), wave(0.0006, 0.1, 15))
    arm = panel(soft, rest, (), 0.0040, 0.012, 0.016, mat="C_Tan")
    car.add("Cabin_Console", arm + sewn(arm, soft, offset(rest, -0.010), 0.0054, 0.0040, 0.0007, closed=True, seed=5) + Geo.join([sewn(over, hide, c_, 0.0072, 0.0052, 0.0007, seed=8 + k) for k, c_ in enumerate(lines)]), 0.022)
    # The tongue.
    f = skin.frame(*at(0.0, 0.340))
    f = frame(f[:3, 3] + f[:3, 2] * 0.0065, f[:3, 2], (0, 1, 0))
    o = turnd(rounded(turnd(np.array([(-0.052, -0.175), (0.052, -0.175), (0.062, -0.060), (0.066, 0.080), (0.052, 0.165), (0.0, 0.180), (-0.052, 0.165), (-0.066, 0.080), (-0.062, -0.060)])), [0.020, 0.020, 0.10, 0.10, 0.035, 0.05, 0.035, 0.10, 0.10]))
    Q = Plane(f, [wave(0.0002, 0.1, 4)])
    def big(word):
        ring = lathe(bent([(0.0170, -0.001), (0.0170, 0.0060), (0.0155, 0.0084), (0.0132, 0.0086), (0.0122, 0.0070)], [0, 0.0016, 0.0010, 0.0010, 0], 3), 64, mat="C_Silver")
        return Fitting(ring + lathe(bent([(0.0123, 0.0064), (0.0120, 0.0076), (0.0, 0.0079)], 0.0008, 4), 56, mat="C_Vent") + text(word, 0.0026 if len(word) > 2 else 0.0062, "bahnschrift", "C_White").move(0, 0, 0.0080), Hole(circle(0.0164, 56), 0.004, 0.0005))
    key = lambda w, h, l: button(w, h, 0.0020, 0.0022, 0.0007, mat="C_Vent", legend=l)
    red = button(0.0340, 0.0240, 0.0024, 0.0040, 0.0010, mat="C_Red", legend=icon("hazard", 0.0100, "C_White"))
    placed = [(big("R"), -0.0330, 0.1150), (big("AUTO"), 0.0330, 0.1150), (big("LAUNCH"), 0.0, 0.1420), (red, 0.0, 0.0840), (key(0.0300, 0.0190, icon("up", 0.0070, "C_White")), -0.0180, 0.0500), (key(0.0300, 0.0190, icon("up", 0.0070, "C_White")), 0.0180, 0.0500)]
    holes, things = fit(Q, placed)
    car.add("Cabin_Console", panel(Q, o, holes, 0.0020, 0.012, 0.010, mat="C_Spoke") + things, 0.022)
    # The lid of the small box between the buttons and the armrest.
    lid = turnd(rounded(turnd(np.array([(-0.040, -0.150), (0.040, -0.150), (0.044, -0.030), (0.034, 0.018), (-0.034, 0.018), (-0.044, -0.030)])), 0.014))
    L = Plane(shifted(f, z=0.0030), [pad(lid, 0.0060, 0.030), wave(0.0003, 0.08, 6)])
    car.add("Cabin_Console", panel(L, lid, (), 0.0030, 0.008, 0.009, mat="C_Hide") + text("Ferrari", 0.0085, "timesbi", "C_Silver").at(shifted(L.frame(0.0, -0.110), z=0.0002)), 0.022)


# --- the doors -------------------------------------------------------------------------------------------------------------------------------------------------------------------
BELT = np.array([(0.985, -0.800, 0.140), (0.80, -0.808, 0.146), (0.70, -0.808, 0.150), (0.60, -0.808, 0.152), (0.50, -0.808, 0.157), (0.40, -0.808, 0.162), (0.30, -0.808, 0.170), (0.20, -0.807, 0.179), (0.10, -0.806, 0.188), (0.00, -0.804, 0.196), (-0.10, -0.803, 0.206), (-0.20, -0.797, 0.218), (-0.30, -0.782, 0.232)])[::-1]
xb = lambda y: float(np.interp(y, BELT[:, 0], BELT[:, 1]))
zb = lambda y: float(np.interp(y, BELT[:, 0], BELT[:, 2]))
ARM = lambda y: float(np.interp(y, (-0.29, -0.10, 0.10, 0.35, 0.55, 0.70, 0.985), (0.070, 0.098, 0.106, 0.100, 0.076, 0.050, 0.034)))
RISE = lambda y: float(np.interp(y, (-0.29, 0.10, 0.45, 0.70, 0.985), (-0.030, -0.040, -0.055, -0.080, -0.110)))


def door_skin():
    cage = []
    for y in (0.985, 0.88, 0.76, 0.64, 0.52, 0.40, 0.28, 0.16, 0.04, -0.08, -0.19, -0.29):
        x, z, arm, r = xb(y), zb(y), ARM(y), RISE(y)
        cage.append([(x + 0.0040, y, z - 0.004), (x + 0.0100, y, z + 0.0085), (x + 0.0460, y, z + 0.0040), (x + 0.0390, y, z - 0.055), (x + 0.0300, y, r + 0.055), (x + arm * 0.86, y, r + 0.010), (x + arm, y, r - 0.012), (x + arm * 0.90, y, r - 0.050), (x + 0.040, y, r - 0.105), (x + 0.024, y, -0.330)])
    return loft(cage, [0, 0.0055, 0.018, 0.06, 0.045, 0.016, 0.018, 0.025, 0.05, 0], 0.012, (0, 0.35, 0.10), 6)


def door():
    skin = door_skin()
    # v runs down the door (the window's edge at v = 0) while u runs back.
    if skin.find((xb(0.4) + 0.03, 0.40, -0.25))[1] < skin.find((xb(0.4) + 0.04, 0.40, 0.12))[1]:
        raise SystemExit("the door's skin runs the other way: turn its panels round")
    U, V, k = skin.U, skin.V, 0.0006
    def line(points):
        c = spline(np.array([skin.find(p) for p in points]), 0.010)
        c = c[np.argsort(c[:, 0])]
        return c[(c[:, 0] > 0.004) & (c[:, 0] < U - 0.004)]
    ys = np.linspace(0.975, -0.28, 14)
    upper = line([(xb(y) + 0.043, y, zb(y) - np.interp(y, (-0.28, 0.4, 0.975), (0.062, 0.048, 0.036))) for y in ys])
    under = line([(xb(y) + ARM(y) * 0.94, y, RISE(y) - 0.040) for y in ys])
    over = line([(xb(y) + 0.034, y, RISE(y) + 0.040) for y in ys])
    top_o = region([(0.003, 0.002), (U - 0.003, 0.002)], [(U - 0.003, upper[-1][1] - k), *(upper - (0, k))[::-1], (0.003, upper[0][1] - k)])
    mid_o = region([(0.003, upper[0][1] + k), *(upper + (0, k)), (U - 0.003, upper[-1][1] + k)], [(U - 0.003, over[-1][1] - k), *(over - (0, k))[::-1], (0.003, over[0][1] - k)])
    arm_o = region([(0.003, over[0][1] + k), *(over + (0, k)), (U - 0.003, over[-1][1] + k)], [(U - 0.003, under[-1][1] - k), *(under - (0, k))[::-1], (0.003, under[0][1] - k)])
    low_o = region([(0.003, under[0][1] + k), *(under + (0, k)), (U - 0.003, under[-1][1] + k)], [(U - 0.003, V - 0.003), (0.003, V - 0.003)])
    clear = lambda c: c[(c[:, 0] > 0.012) & (c[:, 0] < U - 0.012)]
    roll = skin.lifted(pad(top_o, 0.0020, 0.012), wave(0.0006, 0.16, 34))
    piece = panel(roll, top_o, (), 0.0022, 0.010, 0.017, mat="C_Hide")
    piece = piece + sewn(piece, roll, clear(upper - (0, 0.0075)), 0.0058, 0.0042, 0.00066, seed=36)
    # The middle: tan, a pressed line swinging down it, the release lever in its cup.
    swing_ = line([(xb(y) + 0.038, y, z) for y, z in ((0.93, 0.075), (0.75, 0.070), (0.55, 0.058), (0.35, 0.050), (0.15, 0.060), (-0.05, 0.085), (-0.24, 0.120))])
    middle = skin.lifted(pad(mid_o, 0.0026, 0.014), groove(clear(swing_), 0.0022, 0.0050), wave(0.0006, 0.15, 31))
    cup = skin.find((xb(0.47) + 0.036, 0.470, 0.022))
    cup_o = box2(0.118, 0.032, 0.0155) + cup
    piece = piece + panel(middle, mid_o, [Hole(cup_o, 0.014, 0.0022, "C_Vent", "C_Vent")], 0.0022, 0.010, 0.024, mat="C_Tan")
    f = skin.frame(*cup)
    lever = plate(rounded([(-0.050, -0.0085), (0.050, -0.0065), (0.050, 0.0065), (-0.050, 0.0085)], [0.008, 0.006, 0.006, 0.008]), 0.0055, 0.0014, step=0.008, mat="C_Silver").at(shifted(f, z=0.0035, nod=4))
    piece = piece + lever
    # The armrest, soft, sewn along its edge; the windows' and mirrors' switches at its front.
    soft = skin.lifted(pad(arm_o, 0.0050, 0.020), wave(0.0006, 0.13, 32))
    rest = panel(soft, arm_o, (), 0.0026, 0.010, 0.023, mat="C_Tan")
    piece = piece + rest + sewn(rest, soft, clear(over + (0, 0.0090)), 0.0060, 0.0044, 0.00070, seed=37)
    piece = piece + backing(skin, 0.055, V - 0.004)
    # Below: tan leather, the loudspeaker's cloth in front.
    net = region([skin.find((xb(y) + 0.034, y, z)) for y, z in ((0.93, -0.215), (0.62, -0.175))], [skin.find((xb(y) + 0.034, y, z)) for y, z in ((0.44, -0.305), (0.93, -0.310))], r=0.03)
    lowr = skin.lifted(pad(low_o, 0.0020, 0.012), wave(0.0008, 0.18, 35))
    piece = piece + panel(lowr, low_o, [Hole(net, 0.008, 0.0030, "C_Carpet", "C_Tan")], 0.0022, 0.010, 0.030, mat="C_Tan")
    waist = np.array([(xb(y) + 0.0050, y, zb(y) + 0.0068) for y in np.linspace(0.84, -0.28, 38)])            # further ahead it came up through the paint at the mirror's foot
    piece = piece + sweep(waist, box2(0.009, 0.012, 0.003, 3), up=(0.25, 0, 1), mat="C_Rubber")
    # The mirror's corner: a black plate inside the fixed triangle.
    c = np.array([(xb(0.965) + 0.010, 0.965, 0.150), (xb(0.735) + 0.010, 0.735, 0.154), (-0.768, 0.735, 0.228), (-0.752, 0.790, 0.236), (-0.762, 0.880, 0.196), (-0.778, 0.950, 0.164)])
    n = unit(np.cross(c[2] - c[0], c[1] - c[0]))
    n = n if n[0] > 0 else -n
    P = Plane(frame(c.mean(0) + n * 0.006, n, (0, 0, 1)))
    o = np.array([P.find(q) for q in c])
    o = rounded(turnd(o), 0.007)
    piece = piece + panel(P, o, (), 0.0030, 0.012, 0.010, mat="C_Vent")
    for s, g in ((-1, piece), (1, mirrored(piece))):
        car.add("Cabin_Door_L" if s < 0 else "Cabin_Door_R", g, 0.036)
    dark = shade(skin, 0.0190, 0.045)                                         # behind the lever's cup and the loudspeaker, or it darkens their baked light
    car.add("Cabin_Shade", dark + mirrored(dark), 0.12)


def seats():
    car.add("Cabin_Seats", seat(car, X - 0.010, "C_Tan", "C_Tan", "C_Hide", flutes=6) + seat(car, -X + 0.010, "C_Tan", "C_Tan", "C_Hide", flutes=6).shift_uv(0.11, 0.07), 0.055)
    for s in (-1, 1):
        path = [(s * 0.655, -0.235, 0.215), (s * 0.600, -0.120, 0.190), (s * 0.560, -0.040, 0.090), (s * 0.545, 0.030, -0.060), (s * 0.555, 0.110, -0.215), (s * 0.640, 0.135, -0.330)]
        nor = [(-s * 0.3, 0.5, 0.8), (-s * 0.1, 0.8, 0.5), (0, 1, 0.3), (0, 1, 0.2), (0, 0.9, 0.3), (-s * 0.4, 0.8, 0.3)]
        car.add("Cabin_Seats", belt(path, nor), 0.055)


only = next((a[5:].split(",") for a in sys.argv if a.startswith("only=")), None)
want = lambda n: only is None or n in only
if want("wheel"):
    car.steering(W, wheel())
if want("dash"):
    dash()
    band()
    base_border()
if want("pods"):
    middle_pod()
    left_pod()
    right_pod()
if want("binnacle"):
    binnacle()
    surround()
    gauges()
    column()
if want("lower"):
    lower_dash()
    climate()
if want("roof"):
    pillars()
    roof()
    quarter()
if want("mirror"):
    rear_mirror()
if want("paint"):
    car.add("Cabin_Cover", cover_paint(car, "C_Trim"), 0.12)
if want("tub"):
    tub()
if want("tunnel"):
    tunnel()
if want("door"):
    door()
if want("seats"):
    seats()
if only is None or want("look"):
    D = shifted(F, *DIAL, 0.0112)
    car.sees({"revs": (D, 0.043), "left": (shifted(F, -0.122, -0.0150), 0.026), "right": (shifted(F, 0.113, -0.0150), 0.026)})
    for n, p in (("rev counter", D[:3, 3]), ("wheel's top", W[:3, 3] + W[:3, 1] * 0.183), ("hood's top", on_plane(np.array([[0.0, 0.093]]), 0.053)[0]), ("middle vent", (-0.093, 0.73, 0.075)), ("mirror", (0, 0.505, 0.42)), ("passenger's vent", (0.625, 0.726, 0.075)), ("badge", (0.43, 0.752, 0.132))):
        log(f"  {n} in the picture at {look(car, p)}")
    car.slice(x=X, name="new_x", low=(0.35, -0.25), high=(1.45, 0.55))
    car.slice(x=0.0, name="new_0", low=(0.35, -0.35), high=(1.45, 0.55))
    car.slice(x=0.30, name="new_p", low=(0.35, -0.35), high=(1.45, 0.55))
    car.slice(y=0.40, name="new_y", low=(-1.0, -0.50), high=(0.1, 0.60))
car._bake = even_shade()
keep_in(car)
clear_of_arch(car)
tuck(car)                                                                 # the doors as well: the mirrors' corner plates came through the paint and lay on it as light lines
# The old windscreen's black band where the new header stands (last: the scans above need it), cut through right behind the header's nose (y 0.482), which hides the edge. Its triangles are long: with whole
# ones gone, what was left hung out in front of the nose as a torn edge, or, further forward, stood over the mirror as a row of spikes.
car.drop(node=r"^ScreenInnerBand$", low=(-0.9, -0.9, 0.0), high=(0.9, 0.484, 0.9), cut=True)
car.finish(occlusion=not QUICK, windows=1.0, floor=0.12, floors={"Cabin_Roof": 0.9}, to=None if "to=car" in sys.argv or only is None else car.work + "/trial")
