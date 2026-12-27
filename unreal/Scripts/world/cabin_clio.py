"""The clio's cabin (Renault Clio II phase 2, 1.6 16V, 2001-05), from photographs: charcoal upper dashboard with the double-arched instrument hood and the display's cowl over two vents, a silver strip, light grey
lower half, doors and pillars, grey cloth seats.

blender --background --factory-startup --python cabin_clio.py [-- quick] [to=<folder>]"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cabin_hatch import *  # noqa: E402,F403
from cabin_old import Old, smooth_box  # noqa: E402

QUICK = "quick" in sys.argv
TO = next((a[3:] for a in sys.argv if a.startswith("to=")), None)
car = start("clio")
XC = 0.0125                                                     # the old model stands 12 mm off its middle
X = -0.300
old = Old(car)
# The front half of the old cabin leaves; the outside's black parts, window frames, cowl and wipers belong to the same nodes and stay.
car.drop(node="Object_8$", low=(-0.700, -0.62, -0.345), high=(0.725, 0.64, 0.236))
car.drop(node="Object_8$", low=(-0.665, 0.28, 0.236), high=(0.690, 0.64, 0.345))
car.drop(node="Object_8$", low=(-0.640, -0.62, 0.236), high=(0.665, -0.12, 0.515))
car.drop(node="Object_8$", low=(-0.120, 0.02, 0.580), high=(0.145, 0.125, 0.692))
car.drop(node="Object_9$")
# The old trim of the front pillars stood 31 to 40 mm into the cabin; the new one had to go over it and hid 14.6 degrees of the road. The boxes hold its 343 triangles and no other of that node,
# to which the window frames, the cowl and the wipers belong.
OLD_TRIM = (
    ((-0.5108, 0.0560, 0.6340), (-0.4973, 0.0938, 0.6673)), ((-0.5219, 0.0908, 0.6096), (-0.5148, 0.1386, 0.6448)), ((-0.5719, 0.0742, 0.5805), (-0.5275, 0.1893, 0.6186)),
    ((-0.5688, 0.2548, 0.4974), (-0.5599, 0.2906, 0.5480)), ((-0.5809, 0.2501, 0.4895), (-0.5731, 0.3330, 0.5182)), ((-0.5823, 0.1431, 0.5082), (-0.5376, 0.2365, 0.5772)),
    ((-0.5916, 0.1779, 0.4874), (-0.5871, 0.3508, 0.5427)), ((-0.6009, 0.2094, 0.4927), (-0.5974, 0.2443, 0.5196)), ((-0.6332, 0.4570, 0.3690), (-0.6210, 0.5082, 0.3974)),
    ((-0.6390, 0.5181, 0.3541), (-0.6337, 0.5403, 0.3578)), ((-0.6908, 0.4596, 0.2405), (-0.6658, 0.5130, 0.3119)), ((-0.7031, 0.4777, 0.2683), (-0.6940, 0.4891, 0.2899)),
    ((-0.6784, 0.4201, 0.3224), (-0.6079, 0.4488, 0.4265)), ((-0.6055, 0.3724, 0.4094), (-0.5940, 0.4033, 0.4717)), ((-0.6659, 0.3736, 0.3535), (-0.6075, 0.4158, 0.4398)),
    ((-0.6329, 0.2546, 0.3965), (-0.5776, 0.3688, 0.4848)), ((-0.6426, 0.3434, 0.4131), (-0.6424, 0.3436, 0.4133)), ((-0.5015, 0.0348, 0.6514), (-0.4859, 0.0467, 0.6873)),
    ((-0.5527, 0.0351, 0.6234), (-0.5214, 0.0547, 0.6318)), ((-0.5438, -0.0761, 0.6429), (-0.4497, 0.0348, 0.6912)), ((0.6899, 0.5083, 0.2405), (0.7023, 0.5130, 0.2578)),
    ((0.6585, 0.5181, 0.3541), (0.6638, 0.5403, 0.3578)), ((0.7081, 0.4829, 0.2604), (0.7291, 0.4954, 0.2817)), ((0.6578, 0.4988, 0.2478), (0.6999, 0.5082, 0.3737)),
    ((0.6411, 0.4486, 0.2897), (0.7202, 0.4825, 0.4053)), ((0.5469, 0.0742, 0.5805), (0.5979, 0.1893, 0.6186)), ((0.5354, 0.0566, 0.6169), (0.5464, 0.1386, 0.6448)),
    ((0.5222, 0.0560, 0.6463), (0.5336, 0.0938, 0.6673)), ((0.5753, 0.2355, 0.5206), (0.5923, 0.2906, 0.5581)), ((0.5628, 0.1431, 0.5303), (0.6176, 0.2226, 0.5772)),
    ((0.6166, 0.2094, 0.4927), (0.6269, 0.2443, 0.5196)), ((0.5933, 0.2183, 0.4895), (0.6057, 0.3330, 0.5182)), ((0.6327, 0.3686, 0.3535), (0.6919, 0.4408, 0.4265)),
    ((0.6193, 0.3765, 0.4094), (0.6325, 0.4158, 0.4588)), ((0.6188, 0.3647, 0.4392), (0.6191, 0.3726, 0.4717)), ((0.6119, 0.3434, 0.4021), (0.6686, 0.3567, 0.4876)),
    ((0.6483, 0.2795, 0.4257), (0.6589, 0.3281, 0.4652)), ((0.6028, 0.2546, 0.4209), (0.6406, 0.3394, 0.4848)), ((0.5120, -0.0761, 0.6514), (0.5631, 0.0467, 0.6860)),
    ((0.4749, -0.0630, 0.6790), (0.5110, 0.0363, 0.6912)), ((0.5382, -0.0050, 0.6234), (0.5787, 0.0547, 0.6493)),
)
for low_, high_ in OLD_TRIM:
    car.drop(node="^Object_8$", low=low_, high=high_)
car.seat(eye=(X, -0.262, 0.506))

car.material("C_Skin", "plastic_coarse", (0.0345, 0.035, 0.0357), rough=1.03)               # all but neutral: the sky on it makes it blue enough
car.material("C_Hard", "plastic_fine", (0.036, 0.037, 0.039), rough=1.08, bump=0.6)
car.material("C_Small", "plastic_fine", 0.032, rough=0.95, bump=0.35)
car.material("C_Tunnel", "plastic_fine", 0.031, rough=1.2, bump=0.5)
car.material("C_Mask", "plastic_fine", (0.105, 0.107, 0.111), rough=0.98, bump=0.5)
car.material("C_Strip", "metal_satin", (0.36, 0.365, 0.37), rough=1.0, metal=0)
car.material("C_Light", "plastic_coarse", (0.285, 0.283, 0.270), rough=1.02)
car.material("C_LightFine", "plastic_fine", (0.330, 0.328, 0.315), rough=1.06, bump=0.6)
car.material("C_Post", "plastic_fine", (0.165, 0.164, 0.157), rough=1.06, bump=1.2, size=1.9)     # the pillars: in photographs a middle grey between the light lining and the dark dash, with an even moulded grain
car.material("C_Wheel", "leather_wheel", (0.034, 0.035, 0.037), rough=1.0)
car.material("C_Pad", "plastic_coarse", (0.0345, 0.035, 0.0357), rough=1.03, bump=0.8)
car.material("C_Cloth", "cloth_a", (0.205, 0.212, 0.222))
car.material("C_ClothSide", "cloth_b", (0.150, 0.156, 0.165))
car.material("C_Insert", "cloth_b", (0.260, 0.258, 0.245))
car.material("C_Thread", "thread", (0.16, 0.165, 0.175))
car.material("C_Lining", "lining_cloth", (0.500, 0.495, 0.475))
car.material("C_Visor", "vinyl", (0.430, 0.425, 0.405), rough=0.96, specular=0.32)
car.material("C_Carpet", "carpet", (0.050, 0.051, 0.054))
car.material("C_Boot", "leather_fine", 0.034, rough=1.05)
car.material("C_RedPrint", "plain", (0.50, 0.035, 0.020), rough=0.6)
car.material("C_Blue", "plain", (0.05, 0.22, 0.55), rough=0.6)
car.material("C_Needle", "plain", (0.92, 0.10, 0.02), rough=0.45, lit=(0.9, 0.10, 0.02))

W = frame((X, 0.158, 0.195), (0, -0.9315, 0.3635))             # the wheel's hub, z up the column
F = frame((X, 0.374, 0.2140), (0, -0.930, 0.3675))             # the instruments' face, its middle
L = frame((X, 0.322, 0.2275), (0, -0.985, -0.170))             # the hood's lip
GX = np.array([0, 0.11, 0.21, 0.31, 0.41, 0.51, 0.575, 0.612, 0.66])
GY = np.array([0.721, 0.720, 0.717, 0.711, 0.700, 0.681, 0.655, 0.643, 0.590])
glass_y = lambda x: float(np.interp(abs(x - XC), GX, GY))
both = lambda g, turned=True: g + (g.mirror(0, XC).shift_uv(0.137, 0.071) if turned else g.mirror(0, XC))


# --- the dashboard's upper skin -------------------------------------------------------------------------------------------------------------------------------------------------
def section(x):
    d = abs(x - XC)
    e = float(smooth((d - 0.44) / 0.06))                        # the ends, where the vents sit, stand steeper
    # Past the vents the same skin runs on to the door, its front edge rounding off into the corner under the pillar's foot: a piece of its own there read as a hole behind a board.
    q = min(max((d - 0.6345) / 0.0940, 0.0), 1.0)
    back, rise = 0.158 * (1 - math.sqrt(1 - q * q)), 0.020 * q * q
    return [(x, 0.385 + back, 0.099), (x, 0.348 + back, 0.104), (x, 0.334 + back, 0.165 - 0.012 * e), (x, 0.386 - 0.020 * e + back, 0.2760 - 0.010 * e + rise), (x, 0.555 + 0.30 * back, 0.2870 - 0.006 * e + rise),
            (x, (glass_y(x) - 0.010) * (1 - q) + 0.625 * q, 0.3080 - 0.004 * e + 0.5 * rise)]


XS = [-0.716, -0.700, -0.676, -0.650, -0.622, -0.585, -0.545, -0.505, -0.465, -0.40, -0.25, -0.10, 0.10, 0.25, 0.40, 0.49, 0.53, 0.57, 0.61, 0.647, 0.675, 0.701, 0.725, 0.741]
bare = loft([section(x) for x in XS], [0, 0.010, 0.060, 0.060, 0.20, 0], 0.010, ABOVE)
front = lambda pts, s=None: (s or bare).drop([(p[0], 0.0, p[1]) for p in pts], (0, 1, 0))
above = lambda pts, s=None: (s or bare).drop([(p[0], p[1], 0.60) for p in pts], (0, 0, -1))


def end_vent(w, h, seed, wheel_side):
    """The dash's outer vents: a grey frame, six level vanes with a broad tab, a thumb wheel on the inner side."""
    v = vent(w, h, 6, 0.040, -8, 6, 8, 0.0055, 0.0030, 0.012, 0.0125, 0.0018, False, "C_Mask", "C_Small", seed=seed)
    g = v.geo + block(0.020, 0.0085, 0.0060, 0.0025, 0.0012, dish=0.0006, mat="C_Small").move(0.004, 0.0, -0.0035)
    slot = lathe(bent([(0.0160, -0.0022), (0.0166, -0.0016), (0.0166, 0.0016), (0.0160, 0.0022)], 0.0004, 2), 120, mat="C_Small", wobble=lambda a, r, z: r - 0.0005 * (np.cos(a * 40) > 0.2)).turn(90, (0, 1, 0))
    g += slot.move(wheel_side * (w / 2 - 0.0130), 0, -0.0130)
    return Fitting(g, v.hole)


def dash():
    skin = bare.lifted(wave(0.0006, 0.19, 11))
    things = [(end_vent(0.112, 0.068, 1, 1), *front([(-0.553, 0.2020)])[0]), (end_vent(0.112, 0.068, 2, -1), *front([(0.578, 0.2020)])[0])]
    # Round loudspeaker lids at both ends of the top.
    for x in (-0.512, 0.537):
        lid = panel(FLAT.lifted(Lift(lambda uv: 0.0012 * (1 - (np.hypot(uv[:, 0], uv[:, 1]) / 0.05) ** 2))), circle(0.0405, 72), [Hole(rect(-0.030 * math.sqrt(max(0.05, 1 - (k / 0.034) ** 2)), k - 0.0011, 0.030 * math.sqrt(max(0.05, 1 - (k / 0.034) ** 2)), k + 0.0011, 0.001), 0.002, 0.0003, floor="C_Dark") for k in np.arange(-0.030, 0.0301, 0.0050)], 0.0010, 0.004, 0.010, mat="C_Hard")
        things.append((Fitting(lid.move(0, 0, 0.0006), circle(0.0412, 72)), *above([(x, 0.500)])[0]))
    # The little sensor in the middle, at the windscreen.
    things.append((Fitting(lathe(bent([(0.0105, 0.0), (0.0100, 0.0020), (0.0060, 0.0042), (0.0, 0.0050)], 0.002, 4), 40, mat="C_Small"), circle(0.0108, 40)), *above([(XC, 0.655)])[0]))
    holes, geo = fit(skin, things)
    # Under the hood and the middle tower it is open.
    ccw = lambda q: q if area2(q) > 0 else q[::-1]
    holes.append(Hole(rounded(ccw(np.vstack([front([(-0.462, 0.122), (-0.138, 0.122)]), above([(-0.142, 0.365), (-0.185, 0.430), (-0.415, 0.430), (-0.458, 0.365)])])), 0.012, True, 4), 0.004, 0.001))
    holes.append(Hole(rounded(ccw(np.vstack([front([(XC - 0.098, 0.122), (XC + 0.098, 0.122)]), above([(XC + 0.096, 0.372), (XC + 0.070, 0.400), (XC - 0.070, 0.400), (XC - 0.096, 0.372)])])), 0.010, True, 4), 0.004, 0.001))
    # The defroster's slots, a parting line before them.
    for a, b in ((-0.545, -0.31), (-0.29, -0.045), (0.070, 0.315), (0.335, 0.570)):
        x = np.linspace(a, b, 40)
        g = np.array([glass_y(q) for q in x])
        o = above(np.vstack([np.c_[x, g - 0.052], np.c_[x, g - 0.038][::-1]]))
        holes.append(Hole(rounded(o, 0.004, True, 3), 0.012, 0.0012, floor="C_Dark"))
        fins = [taper(box2(0.0022, 0.0135), box2(0.0016, 0.0135), 0.011, 0.0005, 2, mat="C_Small").at(skin.frame(*above([(q, glass_y(q) - 0.045)])[0], out=-0.0118)) for q in np.arange(a + 0.008, b - 0.004, 0.0125)]
        geo += Geo.join(fins)
    x = np.linspace(-0.612, 0.637, 160)
    line = above(np.c_[x, [glass_y(q) - 0.088 for q in x]])
    whole = rect(0.0015, 0.0015, bare.U - 0.0015, bare.V - 0.001, 0.004)
    car.add("Cabin_Dash", panel(skin.lifted(groove(line, 0.0022, 0.0016)), whole, holes, 0.0030, 0.012, 0.0085, mat="C_Skin") + geo, 0.012)
    # The rubber along the glass's foot; its ends dive into the skin, or they stand there as two cut discs beside the pillars' feet.
    x = np.linspace(-0.615, 0.640, 90)
    line = np.stack([x, [glass_y(q) - 0.011 for q in x], np.full(len(x), 0.3085)], 1)
    line = np.vstack([line[0] + (-0.0075, -0.002, -0.028), line[0] + (-0.0060, -0.001, -0.011), line, line[-1] + (0.0060, -0.001, -0.011), line[-1] + (0.0075, -0.002, -0.028)])
    car.add("Cabin_Dash", pipe(line, 0.0042, 8, mat="C_Rubber"))


def corners():
    """Under the dash's ends a trim closes the footwell's front corner."""
    k = loft([[(-0.560, 0.610, z), (-0.632, 0.590, z), (-0.6640, 0.535, z), (-0.6780, 0.462, z)] for z in (-0.345, -0.20, -0.05, 0.10, 0.19)], [0, 0.030, 0.030, 0], 0.016, (1.0, -0.8, 0)).lifted(wave(0.0006, 0.2, 17))
    # Between the door's sail and the pillar's foot the car's paint glowed through a chink: a black plate stands behind it, a few millimetres off the body's wall.
    p = strip(np.array([[(-0.705, 0.525, z), ((x - 0.705) / 2, (y + 0.525) / 2, z), (x, y, z)] for x, y, z in ((-0.7410, 0.537, 0.232), (-0.7385, 0.537, 0.255), (-0.7350, 0.537, 0.270), (-0.7265, 0.535, 0.284))]), mat="C_Dark")
    # Its outer edge runs back along the body's wall: past the bare edge a slit of a millimetre still showed the paint, a bright dot at the pillar's foot.
    lip = strip(np.array([[(x, y, z), (x + 0.0006, y - 0.020, z)] for x, y, z in ((-0.7410, 0.537, 0.232), (-0.7385, 0.537, 0.255), (-0.7350, 0.537, 0.270), (-0.7265, 0.535, 0.284))]), mat="C_Dark")
    return k.sheet(0.018, "C_LightFine") + facing(p, (0, -1, 0)) + facing(lip, (1, 0, 0))


def border():
    """The black band baked onto the windscreen's edge, along its foot and up both pillars: without it the painted scuttle shows through the corners."""
    G = np.array([(x, y, z) for x in np.linspace(-0.54, 0.565, 24) for y in np.linspace(0.16, 0.64, 25) for z in [car.shell.glass_over(x, y, 0.2)] if z is not None and y < glass_y(x) - 0.012])
    base = lambda x, y: np.stack([np.ones(len(x)), y, y ** 2, y ** 3, (x - XC) ** 2, (x - XC) ** 4, (x - XC) ** 2 * y, (x - XC) ** 2 * y ** 2, (x - XC) ** 4 * y], 1)
    k = np.linalg.lstsq(base(G[:, 0], G[:, 1]), G[:, 2], rcond=None)[0]
    print("[cabin] the windscreen's surface fits within", (np.abs(base(G[:, 0], G[:, 1]) @ k - G[:, 2]).max() * 1000).round(1), "mm")
    lip = lambda y: float(np.interp(y, [0.40, 0.585], [0.022, 0.004]))
    side = [((float(np.interp(y, WY, WX)) - 0.003, y), (float(np.interp(y, WY, WX)) + lip(y) + float(np.interp(y, [0.06, 0.45], [0.008, 0.015])), y)) for y in np.arange(0.06, 0.47, 0.04)]
    side += [((-0.6420, 0.502), (-0.5955, 0.490)), ((-0.6590, 0.555), (-0.6030, 0.530)), ((-0.6620, 0.612), (-0.6020, 0.562)), ((-0.6380, 0.656), (-0.5890, 0.588)), ((-0.5900, 0.672), (-0.5620, 0.609))]
    foot = [((x, glass_y(x) + 0.005), (x, glass_y(x) - 0.037)) for x in np.linspace(-0.520, XC, 9)]
    half = side + foot
    rows = np.array(half + [((2 * XC - a[0], a[1]), (2 * XC - b[0], b[1])) for a, b in half[-2::-1]])
    n = 300
    out, inn = (evenly(spline(rows[:, i], 0.004), 0.004) for i in (0, 1))
    out, inn = (np.stack([np.interp(np.linspace(0, 1, n), lengths(q) / lengths(q)[-1], q[:, a]) for a in (0, 1)], 1) for q in (out, inn))
    w = np.linspace(0, 1, 5)[None, :, None]
    P = out[:, None] * (1 - w) + inn[:, None] * w
    z = (base(P[..., 0].ravel(), P[..., 1].ravel()) @ k).reshape(P.shape[:2])
    g = strip(np.concatenate([P, z[..., None] - 0.0030], -1), mat="C_Dark")
    # Under the glass's lower corners and its foot a curtain of the same black: the car's paint and the sun showed through the gap between the pillar's foot, the dash's end and the glass.
    edge = np.concatenate([P[:, 0], z[:, :1] - 0.0030], 1)
    edge = edge[edge[:, 1] > 0.520]
    low = np.interp(edge[:, 1], [0.520, 0.570, 0.610, 0.645], [0.270, 0.252, 0.232, 0.175])      # well under the cheek and the dash's end: the sun drew teeth on the dash through the chinks (0.93)
    # Behind the pillar's foot: hanging straight down its edge cut through the trim, a black slit over the joint (0.93).
    back = np.maximum(edge[:, 1], 0.645) - edge[:, 1]
    hang = strip(np.stack([edge * (1, 1, 1 - q) + np.c_[np.zeros(len(edge)), back * min(1.0, 2.5 * q), low * q] for q in np.linspace(0, 1, 11)], 1), mat="C_Dark")
    return facing(g, (0, 0, -1)) + facing(hang, (0, -1, 0))


def lower():
    """Under the upper skin: silver strip and light glove box at the passenger's side, a dark knee panel at the driver's."""
    x = np.linspace(0.136, 0.640, 60)
    k = np.clip((x - 0.136) / 0.03, 0, 1)
    path = np.stack([x, 0.3480 - 0.004 * np.sin(np.linspace(0, math.pi, 60)), 0.0850 + 0.0025 * np.sin(np.linspace(0, math.pi, 60))], 1)
    # A swept half round: its section stands (out of the dash, up).
    s = loft([[(q[0], q[1] + 0.010, q[2] + 0.0165 * t), (q[0], q[1] - 0.004, q[2] + 0.0150 * t), (q[0], q[1] - 0.0115, q[2]), (q[0], q[1] - 0.004, q[2] - 0.0150 * t), (q[0], q[1] + 0.010, q[2] - 0.0165 * t)] for q, t in zip(path[::4], np.sqrt(k[::4] * 0.6 + 0.4))],
             [0, 0.005, 0.016, 0.005, 0], 0.006, (0.3, -1.0, 0.1)).lifted(wave(0.0002, 0.10, 13))
    car.add("Cabin_Dash", panel(s, s.whole(0.001, 0.003), (), 0.0015, 0.004, 0.008, mat="C_Strip"))
    box = loft([[(q, 0.349, 0.0660), (q, 0.346, 0.0200), (q, 0.378, -0.0750), (q, 0.480, -0.1120)] for q in np.linspace(0.146, 0.640, 7)], [0, 0.05, 0.04, 0], 0.012, (0.3, -1, 0.0))
    fz = lambda px, z: np.array(box.drop([(px, 0.0, z)], (0, 1, 0))[0])
    lid = rounded((lambda q: q if area2(q) > 0 else q[::-1])(np.array([fz(0.160, 0.0600), fz(0.575, 0.0600), fz(0.585, -0.0700), fz(0.180, -0.0700)])), 0.018, True, 6)
    c = fz(0.360, 0.0100)
    pull = Fitting(plate(rounded([(-0.042, -0.012), (-0.030, -0.021), (0.030, -0.021), (0.042, -0.012), (0.042, 0.010), (0.034, 0.017), (-0.034, 0.017), (-0.042, 0.010)], 0.008, True, 5), 0.004, 0.0020, [Hole(rounded([(-0.030, 0.002), (0.030, 0.002), (0.028, 0.012), (-0.028, 0.012)], 0.004, True, 4), 0.012, 0.0015, floor="C_Dark")], mat="C_LightFine").move(0, 0, 0.0014),
                   rounded(np.array([(-0.042, -0.012), (-0.030, -0.021), (0.030, -0.021), (0.042, -0.012), (0.042, 0.010), (0.034, 0.017), (-0.034, 0.017), (-0.042, 0.010)]) * 1.02, 0.008, True, 5))
    fr = box.frame(*c)
    holes, geo = fit(box, [(pull, c[0], c[1], 0 if fr[2, 1] > 0 else 180)])
    car.add("Cabin_Dash", panel(box.lifted(groove(lid, 0.0030, 0.0016, True), wave(0.0006, 0.19, 14)), box.whole(0.001, 0.006), holes, 0.0040, 0.010, 0.013, mat="C_Light") + geo)
    knee = loft([[(q, 0.350, 0.0980), (q, 0.342, 0.0400), (q, 0.378, -0.0750), (q, 0.480, -0.1120)] for q in np.linspace(-0.617, -0.122, 7)], [0, 0.05, 0.04, 0], 0.012, (-0.3, -1, 0.0))
    car.add("Cabin_Dash", panel(knee.lifted(wave(0.0006, 0.19, 15)), knee.whole(0.001, 0.006), (), 0.0040, 0.010, 0.014, mat="C_Skin"))


# --- the instruments ----------------------------------------------------------------------------------------------------------------------------------------------------------------
def opening():
    p = [(0, -0.0700), (0.118, -0.0700), (0.156, -0.0560), (0.169, -0.0050), (0.150, 0.0450), (0.096, 0.0700), (0.044, 0.0665), (0, 0.0635), (-0.044, 0.0665), (-0.096, 0.0700), (-0.150, 0.0450), (-0.169, -0.0050), (-0.156, -0.0560), (-0.118, -0.0700)]
    return evenly(spline(np.array(p), 0.004, True), 0.006, True)


REVS_AT, SPEED_AT = np.array([-0.0735, -0.0020]), np.array([0.0735, -0.0020])
REVS, SPEED = swing(0, 7, 225, 495), swing(0, 220, 222, 498)
WHITE, RED, AMBER = "#e6e4de", "#e02a1c", "#ff9a2e"
R = 0.0485


def instruments(deep):
    o = deep_plate(deep, F)
    d = Picture(car, "dials", 0.330, 0.150, 4096, "#141517", 0.30, 0.010)
    font = "seguisb"
    # The light grey plate between the dials with its row of tell-tales; the display over it.
    # Moulded, not printed: drawn on the lit face the plate glowed white at night (0.93).
    plate_ = rounded([(-0.0290, -0.0480), (0.0290, -0.0480), (0.0290, -0.0046), (-0.0290, -0.0046)], [0.006, 0.006, 0.0012, 0.0012], True, 5)
    windows = [Hole(box2(0.0200, 0.0092, 0.0012) + ((-0.0125, 0.0125)[i % 2], -0.0185 - (i // 2) * 0.0115), 0.0005, 0.0002) for i in range(6)]
    car.add("Cabin_Dash", panel(FLAT, plate_, windows, 0.0006, 0.0006, 0.006, mat="C_Strip").move(0, 0, 0.0007).at(F), 0.012)
    for i, name in enumerate(("brake", "oil", "battery", "belt", "temp", "fog")):
        a, b = (-0.0125, 0.0125)[i % 2], -0.0185 - (i // 2) * 0.0115
        d.shape(box2(0.0200, 0.0092, 0.0012) + (a, b), "#1b1c1f", 0.25)
        d.icon(name, a, b, 0.0050, "#46383a")
    lcd = box2(0.0560, 0.0370, 0.0030, 4) + (0, 0.0160)
    d.shape(lcd, "#17100a", 0.18)
    for s, name, full in ((-1, "fuel", 5), (1, "temp", 4)):
        for k in range(8):
            q = box2(0.0066, 0.0019, 0.0003) + (s * 0.0232, 0.0095 + k * 0.0028)
            if k < full:
                d.shape(q, AMBER)
            else:
                d.line(q, 0.00028, "#7a4a1a", True)
        d.icon(name, s * 0.0232, 0.0040, 0.0046, AMBER)
    for (x, y), scale, numbers, small, form, by in ((REVS_AT, REVS, range(0, 8), np.arange(0.25, 7, 0.25), "{:g}", 10), (SPEED_AT, SPEED, range(20, 221, 20), np.arange(0, 221, 5), "{:g}", 1)):
        d.disc(x, y, R + 0.0010, "#0d0e10", 0.26, "#3c3e42", 0.0005)
        d.ticks(x, y, R - 0.0038, R - 0.0012, scale(small), 0.00045, WHITE)
        for v in numbers:
            k = math.radians(float(scale(v)))
            q = moved2(box2(0.0024, 0.0032, 0.0001), 0, R - 0.0030)
            c, s_ = math.cos(k), math.sin(k)
            d.shape(np.stack([x + q[:, 0] * c + q[:, 1] * s_, y - q[:, 0] * s_ + q[:, 1] * c], 1), WHITE if not (by == 10 and v >= 6.3) else RED)
        d.figures(x, y, R - 0.0118, numbers, scale, 0.0052, WHITE, font, form, squeeze=0.92, by=by)
    x, y = REVS_AT
    d.arc(x, y, R - 0.0026, REVS(6.3), REVS(7), 0.0030, RED)
    d.words("tr/min x100", x, y - 0.0260, 0.0024, WHITE, "segoeui")
    x, y = SPEED_AT
    d.words("km/h", x, y - 0.0260, 0.0028, WHITE, "segoeui")
    d.icon("left", -0.0215, 0.0480, 0.0060, "#1d3a22").icon("right", 0.0215, 0.0480, 0.0060, "#1d3a22").icon("beam", 0.0, 0.0480, 0.0056, "#1c2740")
    d.done(lit=(0.9, 0.75, 0.55))
    whole = clip2(clip2(o, (0, 0.0745), (0, -1)), (0, -0.0745), (0, 1))
    car.add("Cabin_Dash", d.face(whole, z=0.0).at(F))
    rings = Geo.join([lathe(bent([(R + 0.0052, -0.0002), (R + 0.0044, 0.0040), (R + 0.0030, 0.0048), (R + 0.0014, 0.0030), (R + 0.0004, 0.0002)], 0.0010, 4), 128, mat="C_Tunnel").move(c[0], c[1], 0) for c in (REVS_AT, SPEED_AT)])
    frame_ = panel(FLAT, offset(lcd, 0.0030), [Hole(offset(lcd, 0.0002), 0.0014, 0.0005)], 0.0010, 0.0016, 0.008, mat="C_Tunnel").move(0, 0, 0.0014)
    car.add("Cabin_Dash", (rings + frame_).at(F), 0.012)
    n = needle(0.0410, 0.0, 0.0032, 0.0014, 0.0010, 0.0088, 0.0060, 0.0030, hub_mat="C_Small")
    car.needle("rpm", shifted(F, *REVS_AT), n, table(REVS, 0, 7))
    car.needle("speed_kmh", shifted(F, *SPEED_AT), n, table(SPEED, 0, 220))
    car.live("lcd", shifted(F, 0.0, 0.0170, 0.0003), 0.0370, 0.0185, "amber")


# --- the steering wheel -----------------------------------------------------------------------------------------------------------------------------------------------------------------
def wheel():
    arms = [(6, 0.108, 0.060), (174, 0.108, 0.060), (270, 0.108, 0.064)]
    leather, field = rim(0.1835, 0.0150, 0.0160, [Stub(a, reach, w, 0.0190, 0.026, -0.006) for a, reach, w in arms], waves=(0, 0.0), bulges=[(38, 0.0020, 14), (142, 0.0020, 14)], stitch=False, seed=5, band=0.0, voxel=0.0023, mat="C_Wheel")
    made = [leather]
    for a, reach, w in arms:
        o = np.array([(0.055, -0.040), (reach + 0.001, -w / 2 - 0.0002), (reach + 0.001, w / 2 + 0.0002), (0.055, 0.040)])
        f = panel(Plane(np.eye(4), [Lift(lambda uv: 0.0066 * (1 - np.clip(np.abs(uv[:, 1]) / 0.036, 0, 1) ** 2.2))]), rounded(o, 0.003, True, 4), (), 0.0060, 0.018, 0.008, mat="C_Wheel")
        made.append(f.move(0, 0, -0.0040).turn(a))
    # The airbag's cover: a soft shield, broad above, a round field with the emblem.
    o = spline(np.array([(0, 0.0660), (0.050, 0.0640), (0.086, 0.0480), (0.0960, 0.0140), (0.0800, -0.0270), (0.0480, -0.0640), (0, -0.0800), (-0.0480, -0.0640), (-0.0800, -0.0270), (-0.0960, 0.0140), (-0.086, 0.0480), (-0.050, 0.0640)]), 0.005, True)
    o = evenly(o[::-1] if area2(o) < 0 else o, 0.0045, True)
    top = lambda uv: 0.0150 * (1 - np.clip(np.hypot(uv[:, 0] / 0.115, (uv[:, 1] - 0.004) / 0.096), 0, 1) ** 2.0)
    e = np.radians(np.linspace(0, 360, 90, endpoint=False))
    ring = np.stack([0.0390 * np.cos(e), 0.0440 * np.sin(e) + 0.0080], 1)
    skin = Plane(shifted(np.eye(4), z=0.0060), [Lift(top), groove(ring, 0.0014, 0.0016, True), wave(0.0003, 0.07, 5)])
    made.append(panel(skin, o, (), 0.0090, 0.038, 0.007, arc=7, mat="C_Pad"))
    band = panel(FLAT, rounded([(0, -0.0185), (0.0112, 0), (0, 0.0185), (-0.0112, 0)], 0.0012, True, 3), [Hole(rounded([(0, -0.0088), (0.0050, 0), (0, 0.0088), (-0.0050, 0)], 0.0006, True, 3), 0.0014, 0.0004)], 0.0008, 0.0016, 0.004, mat="C_Chrome")
    made.append(wrapped(lathe([(0.0200, 0.0), (0.0190, 0.0012), (0.0, 0.0016)], 64, mat="C_Pad"), skin, 0.0, 0.0080))
    made.append(wrapped(band, skin, 0.0, 0.0080, out=0.0030))
    made.append(wrapped(text("AIRBAG", 0.0042, "arial", "C_Tunnel"), skin, 0.0, -0.0500))
    made.append(lathe(bent([(0.052, -0.090), (0.052, -0.030), (0.040, -0.020)], 0.006), 64, mat="C_Hard"))
    g = Geo.join(made)
    for k in (30, 150, 205, -25):
        g = g.worn((0.168 * math.cos(math.radians(k)), 0.168 * math.sin(math.radians(k)), 0.010), 0.055, 1.2)
    return g


def column():
    o = rounded([(-0.052, -0.060), (0.052, -0.060), (0.060, 0.012), (0.046, 0.034), (-0.046, 0.034), (-0.060, 0.012)], [0.016, 0.016, 0.02, 0.014, 0.014, 0.02], True, 6)
    made = plate(o, 0.180, 0.0060, (), 0.014, arc=5, mat="C_Hard").move(0, 0, -0.046)
    made += Geo.join([sweep(np.array([(s * 0.0590, -0.004, -0.052), (s * 0.0590, -0.004, -0.215)]), box2(0.0012, 0.0012, 0.0003), up=(1, 0, 0), mat="C_Dark") for s in (-1, 1)])
    for s, signs, up_ in ((-1, (("dip", -0.012), ("beam", 0.0), ("fog", 0.012)), 0.010), (1, (("wiper", -0.008), ("rear", 0.008)), 0.014)):
        path = [(s * 0.050, 0.010, -0.080), (s * 0.075, 0.012 + up_ * 0.4, -0.079), (s * 0.102, 0.014 + up_ * 0.8, -0.077), (s * 0.166, 0.018 + up_ * 1.5, -0.071)]
        say = Geo.join([icon(n, 0.0055).move(q if s > 0 else -q, 0, 0) for n, q in signs])
        made += stalk(path, 0.0068, 0.058, 0.0100, 0.92, mat="C_Small", grip="C_Small", legend=say)
    made += lock(0.0165, "C_Small", "C_Small", key=True, turn=10).geo.at(frame((0.066, -0.040, -0.075), (0.85, 0, 0.5), (0, 1, 0)))
    car.add("Cabin_Dash", made.at(W), 0.012)


# --- the middle tower: the display's cowl, the grey mask with two vents, switches, radio, heater ---------------------------------------------------------------------------------------------
def tower():
    # Its body: a rounded front from the cowl down to the console.
    def ring(z, k):
        w = float(np.interp(z, [-0.110, -0.02, 0.10, 0.245], [0.106, 0.112, 0.121, 0.127]))
        y = float(np.interp(z, [-0.110, -0.03, 0.06, 0.16, 0.245], [0.352, 0.337, 0.328, 0.326, 0.343]))
        return [(XC - w - 0.014, 0.470, z), (XC - w - 0.006, y + 0.026, z), (XC - w + 0.010, y + 0.003, z), (XC - 0.045, y, z), (XC + 0.045, y, z), (XC + w - 0.010, y + 0.003, z), (XC + w + 0.006, y + 0.026, z), (XC + w + 0.014, 0.470, z)]
    s = loft([ring(z, 0) for z in (-0.130, -0.08, -0.02, 0.04, 0.10, 0.16, 0.21, 0.236)], [0, 0.022, 0.016, 0.3, 0.3, 0.016, 0.022, 0], 0.010, (XC, -1.0, 0.1))
    at = lambda x, z: np.array(s.drop([(XC + x, 0.0, z)], (0, 1, 0))[0])
    turn = lambda x, z: -math.degrees(math.atan2(s.frame(*at(x, z))[2, 0], s.frame(*at(x, z))[2, 1]))
    ccw = lambda q: q if area2(q) > 0 else q[::-1]
    # The mask over it: grey, two millimetres proud, its lower edge a shallow arch.
    a = np.linspace(-1, 1, 25)
    edge = [(q * 0.1010, 0.1430 - 0.0100 * (1 - q * q)) for q in a] + [(q * 0.1110, 0.2300 + 0.0040 * (1 - q * q)) for q in a[::-1]]
    m = evenly(rounded(ccw(np.array([at(*q) for q in edge])), [0.012] + [0] * 23 + [0.012] + [0.014] + [0] * 23 + [0.014], True, 6), 0.005, True)
    lifted_ = Surface(s.at(np.stack(np.meshgrid(np.linspace(m[:, 0].min() - 0.004, m[:, 0].max() + 0.004, 40), np.linspace(m[:, 1].min() - 0.004, m[:, 1].max() + 0.004, 60), indexing="ij"), -1).reshape(-1, 2), 0.0030).reshape(40, 60, 3))
    mid = lambda x, z: np.array(lifted_.drop([(XC + x, 0.0, z)], (0, 1, 0))[0])
    m2 = np.array([lifted_.find(p) for p in s.at(m, 0.0030)])
    m2 = ccw(m2)
    vt = lambda x, z: -math.degrees(math.atan2(lifted_.frame(*mid(x, z))[2, 0], lifted_.frame(*mid(x, z))[2, 1]))
    air = []
    for x, sd in ((-0.0520, 5), (0.0520, 6)):
        v = vent(0.0790, 0.0660, 6, 0.040, -8, 6, 6, 0.0022, 0.0006, 0.011, 0.0125, 0.0018, False, "C_Mask", "C_Small", seed=sd)
        g = v.geo + block(0.0210, 0.0100, 0.0070, 0.0030, 0.0014, dish=0.0008, mat="C_Small").move(0.006 * (1 if x > 0 else -1), -0.0040, -0.0040)
        air.append((Fitting(g, v.hole), *mid(x, 0.1870), vt(x, 0.187)))
    roller = lathe(bent([(0.0225, -0.0030), (0.0232, -0.0022), (0.0232, 0.0022), (0.0225, 0.0030)], 0.0005, 2), 160, mat="C_Small", wobble=lambda q, r, z: r - 0.0006 * (np.cos(q * 44) > 0.2)).turn(90, (0, 1, 0)).move(0, 0, -0.0190)
    strip_ = panel(FLAT, box2(0.0150, 0.0640, 0.0050), [Hole(box2(0.0074, 0.0330, 0.0020), 0.012, 0.0008, floor="C_Dark")], 0.0014, 0.004, 0.008, mat="C_Hard").move(0, 0, 0.0016) + roller + icon("fan", 0.0050).move(0, 0.0240, 0.0018)
    air.append((Fitting(strip_, box2(0.0140, 0.0630, 0.0045)), *mid(0.0, 0.1870), vt(0, 0.187)))
    holes, geo = fit(lifted_, air)
    car.add("Cabin_Console", panel(lifted_.lifted(wave(0.0002, 0.08, 32)), m2, holes, 0.0022, 0.0060, 0.0085, mat="C_Mask") + geo, 0.012)
    # Switches, radio, heater knobs on the dark lower face.
    things = []
    haz = slab(rounded([(-0.0150, -0.0125), (0.0150, -0.0125), (0.0130, 0.0105), (0.0, 0.0150), (-0.0130, 0.0105)], 0.0075, True, 6), -0.004, 0.0036, 0.0016).mesh(0.0012, "C_Small") + icon("hazard", 0.0105).move(0, 0, 0.0037).tint(1, 0.16, 0.10)
    things.append((Fitting(haz, offset(rounded([(-0.0150, -0.0125), (0.0150, -0.0125), (0.0130, 0.0105), (0.0, 0.0150), (-0.0130, 0.0105)], 0.0075, True, 6), 0.0006)), 0.0, 0.1130))
    things.append((button(0.0300, 0.0135, 0.0022, 0.0025, 0.0008, 0.0004, legend=icon("lock", 0.0058), mat="C_Small"), -0.0700, 0.1140))
    things.append((button(0.0300, 0.0135, 0.0022, 0.0025, 0.0008, 0.0004, legend=icon("rear", 0.0058), mat="C_Small"), 0.0700, 0.1140))
    w, h = 0.1800, 0.0500
    slot = Hole(rounded(box2(0.1180, 0.0052, 0.0020) + (0, 0.0150), 0.002), 0.010, 0.0008, floor="C_Dark")
    r = panel(FLAT, box2(w, h, 0.0040), [slot], 0.0014, 0.010, 0.010, mat="C_Hard")
    r += sweep(np.array([(-0.0610, 0.0105, 0.0004), (0.0, 0.0085, 0.0004), (0.0610, 0.0105, 0.0004)]), box2(0.0010, 0.0010, 0.0003), up=(0, 0, 1), mat="C_Strip")
    r += knob(0.0120, 0.0080, 36, 0.0004, 0.0012, 0.95, "line", 0.0024, "C_Small").geo.move(0.0720, -0.0060, 0) + knob(0.0100, 0.0050, 30, 0.0003, 0.0010, 0.95, None, 0.0020, "C_Small").geo.move(-0.0740, -0.0060, 0)
    for i in range(6):
        r += button(0.0140, 0.0075, 0.0018, 0.0020, 0.0006, 0.0003, 0.0004, 0.004, "C_Small", text(str(i + 1), 0.0028)).geo.move(-0.0440 + i * 0.0176, -0.0010 - 0.0010 * (i % 2), 0)
    for i, t in enumerate(("SRC", "FM", "AM", "RDS", "CD")):
        r += button(0.0150, 0.0065, 0.0016, 0.0020, 0.0005, 0.0003, 0.0004, 0.004, "C_Small", text(t, 0.0022)).geo.move(-0.0380 + i * 0.0190, -0.0135, 0)
    r += text("TUNER LIST", 0.0016, "arial").move(0.058, 0.0215, 0.0001)
    things.append((Fitting(r, box2(w - 0.002, h - 0.002, 0.003)), 0.0, 0.0670))
    for i, x in enumerate((-0.0680, 0.0, 0.0680)):
        k = lathe(bent([(0.0218, -0.0060), (0.0218, 0.0004), (0.0205, 0.0012), (0.0190, -0.0006), (0.0, -0.0006)], 0.0010, 3), 64, mat="C_Small")
        grip = slab(rounded([(-0.0052, -0.0185), (0.0052, -0.0185), (0.0062, 0.0160), (0.0, 0.0198), (-0.0062, 0.0160)], 0.0022, True, 5), -0.002, 0.0125, 0.0022).mesh(0.0012, "C_Strip" if i == 0 else "C_Small")
        k += (grip + ribbon([(0, 0.0180), (0, 0.0080)], 0.0010, z=0.01258)).turn((60, 20, -40)[i])
        for a0, a1, mat in ({0: [(-140, -20, "C_Blue"), (-10, 140, "C_RedPrint")], 1: [(-140, 140, "C_Legend")], 2: [(-140, 140, "C_Legend")]}[i]):
            t = np.radians(np.arange(a0, a1 + 1, 4.0))
            k += ribbon(np.stack([0.0246 * np.sin(t), 0.0246 * np.cos(t)], 1), 0.0010 if i else 0.0022, mat=mat)
        if i == 2:
            k += Geo.join([text(str(n_), 0.0034).move(0.0290 * math.sin(math.radians(q)), 0.0290 * math.cos(math.radians(q)), 0) for n_, q in ((0, -140), (1, -70), (2, 0), (3, 70), (4, 140))])
        if i == 1:
            k += Geo.join([icon(n_, 0.0050).move(0.0300 * math.sin(math.radians(q)), 0.0300 * math.cos(math.radians(q)), 0) for n_, q in (("up", -115), ("screen", 0), ("down", 115))])
        things.append((Fitting(k, circle(0.0222, 60)), x, 0.0020))
    holes, geo = fit(s, [(f, *at(x, z), turn(x, z)) for f, x, z in things])
    holes.append(Hole(offset(m, -0.0040), 0.006, 0.001))
    face_ = s.lifted(wave(0.0003, 0.12, 31), groove(np.array([at(q, 0.0955) for q in np.linspace(-0.108, 0.108, 40)]), 0.0014, 0.0012), groove(np.array([at(q, 0.0350) for q in np.linspace(-0.108, 0.108, 40)]), 0.0014, 0.0012))
    car.add("Cabin_Console", panel(face_, s.whole(0.001, 0.004), holes, 0.0020, 0.004, 0.0095, mat="C_Skin") + geo, 0.012)
    # The cowl with the display.
    L2 = frame((XC, 0.3480, 0.2620), (0, -0.880, 0.475))
    B2 = frame((XC, 0.3980, 0.2680), (0, -0.930, 0.3675))
    o = evenly(rounded([(-0.0980, -0.0290), (0.0980, -0.0290), (0.0800, 0.0300), (-0.0800, 0.0300)], [0.014, 0.014, 0.026, 0.026], True, 8), 0.005, True)
    g, deep = hood(o, L2, B2, lip=(0.0085, 0.0090, 0.0060), mid=((0.0080, 0.090, 0.004), (0.0170, 0.045, -0.006), (0.0070, 0.006, -0.004)), far=((0.0040, 0.250, 0.006), (0.0300, 0.150, -0.030), (0.0060, 0.020, -0.012)),
                   radii=(0, 0.0030, 0.0060, 0.030, 0), shrink=(0.94, 0.90), outer="C_Skin", inner="C_Tunnel", seed=6, step=0.008)
    car.add("Cabin_Console", g, 0.012)
    p = deep_plate(deep, B2)
    d = Picture(car, "display", 0.200, 0.080, 2048, "#0b0b0c", 0.20, 0.003)
    q = -0.0085
    d.shape(box2(0.1180, 0.0270, 0.0030) + (0, q), "#1a0f06", 0.18)
    d.words("98.5", -0.0200, q + 0.0035, 0.0088, AMBER, "digital").words("FM", -0.0480, q + 0.0060, 0.0032, AMBER, "arialbd").words("1", -0.0480, q - 0.0020, 0.0036, AMBER, "digital")
    d.words("+18", -0.0230, q - 0.0085, 0.0042, AMBER, "digital").words("C", -0.0125, q - 0.0085, 0.0030, AMBER, "arialbd").line([(0.0070, q - 0.0110), (0.0070, q + 0.0110)], 0.0003, "#6a3d12")
    d.done(lit=(0.95, 0.95, 0.95))
    car.add("Cabin_Console", d.face(clip2(clip2(p, (0, 0.0395), (0, -1)), (0, -0.0395), (0, 1))).at(B2))
    car.live("clock", shifted(B2, 0.0320, q, 0.0003), 0.0420, 0.0140)


# --- the console between the seats ------------------------------------------------------------------------------------------------------------------------------------------------------
def console():
    path = [(0.420, -0.030), (0.330, -0.118), (0.230, -0.152), (0.100, -0.164), (-0.050, -0.166), (-0.200, -0.170), (-0.420, -0.172)]
    ws = [0.118, 0.110, 0.092, 0.086, 0.080, 0.074, 0.070]
    rows = [[(XC - w - 0.020, y, -0.345), (XC - w - 0.006, y, z - 0.020), (XC - w + 0.010, y, z), (XC + w - 0.010, y, z), (XC + w + 0.006, y, z - 0.020), (XC + w + 0.020, y, -0.345)] for (y, z), w in zip(path, ws)]
    s = loft(rows, [0, 0.020, 0.016, 0.016, 0.020, 0], 0.012, ABOVE)
    at = lambda x, y: np.array(s.drop([(XC + x, y, 0.4)], (0, 0, -1))[0])
    hole = lambda q: (lambda o: o if area2(o) > 0 else o[::-1])(s.drop([(XC + p[0], p[1], 0.4) for p in q], (0, 0, -1)))
    holes = [Hole(hole(circle(0.0560, 72, -0.004, 0.120)), 0.012, 0.0030, floor="C_Dark"), Hole(hole(circle(0.0360, 60, 0.030, 0.238)), 0.045, 0.0030, floor="C_Rubber"), Hole(hole(rect(-0.050, -0.110, 0.050, 0.020, 0.014)), 0.030, 0.0030, floor="C_Rubber")]
    car.add("Cabin_Console", panel(s.lifted(wave(0.0005, 0.18, 33)), s.whole(0.001, 0.005), holes, 0.0040, 0.010, 0.013, mat="C_Light"))
    f = frame((XC - 0.004, 0.120, -0.164), (0, 0, 1), (0, 1, 0))
    g = lathe(bent([(0.0600, -0.002), (0.0590, 0.0050), (0.0540, 0.0060), (0.0525, -0.006)], 0.0016, 4), 96, mat="C_LightFine") + boot(circle(0.0530, 96), 0.0140, 0.095, 5, 0.0060, (0.0, -0.012), 96, 5, "C_Boot")
    base, tip = np.array([0.0, -0.012, 0.080]), np.array([0.0, -0.026, 0.205])
    way = unit(tip - base)
    g += pipe(np.array([base, tip]), 0.0072, 20, up=(1, 0, 0), mat="C_Small")
    k = lathe(bent([(0.0100, 0.0), (0.0150, 0.004), (0.0215, 0.022), (0.0235, 0.040), (0.0200, 0.056)], [0, 0.005, 0.020, 0.016, 0], 6), 60, mat="C_Boot") + lathe(bent([(0.0202, 0.0555), (0.0190, 0.0590), (0.0, 0.0625)], [0, 0.0014, 0], 4), 60, mat="C_Strip")
    grid = Geo.join([ribbon(q, 0.0009, mat="C_Dark") for q in ([(-0.0085, 0.006), (-0.0085, -0.006)], [(0, 0.006), (0, -0.006)], [(0.0085, 0.006), (0.0085, -0.006)], [(-0.0085, 0), (0.0085, 0)])])
    grid += Geo.join([text(t, 0.0030, "arialbd", "C_Dark").move(x, y, 0) for t, x, y in (("1", -0.0085, 0.0088), ("2", -0.0085, -0.0088), ("3", 0, 0.0088), ("4", 0, -0.0088), ("5", 0.0085, 0.0088), ("R", 0.0085, -0.0088))])
    k += grid.move(0, 0, 0.0622)
    g += k.at(frame(tip - way * 0.012, way, (0, 1, 0)))
    car.add("Cabin_Console", g.at(f), 0.012)
    a, b = np.array([XC, -0.290, -0.168]), np.array([XC, -0.090, -0.075])
    way = unit(b - a)
    car.add("Cabin_Console", pipe(np.array([a + way * t for t in np.linspace(0.04, 0.205, 11)]), np.array([0.013, 0.015, 0.0158, 0.016, 0.016, 0.016, 0.016, 0.0158, 0.0155, 0.015, 0.0135]), 26, up=(1, 0, 0), ends="round", mat="C_LightFine")
            + pipe(np.array([b - way * 0.012, b + way * 0.004]), 0.0066, 20, up=(1, 0, 0), ends="round", mat="C_Chrome") + block(0.066, 0.150, 0.016, 0.014, 0.006, mat="C_LightFine").at(frame((XC, -0.270, -0.178), (0, 0, 1), (0, 1, 0))))


# --- the doors ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------
BELT = lambda y: float(np.interp(y, [-0.60, -0.42, -0.27, 0.03, 0.28, 0.50], [0.262, 0.254, 0.238, 0.229, 0.225, 0.222]))


def door():
    def sec(y):
        z = BELT(y)
        k = 0.020 * float(smooth((y - 0.26) / 0.07))
        a = float(smooth((0.215 - y) / 0.05) * smooth((y + 0.40) / 0.06))       # the armrest's length
        return [(-0.7400, y, z - 0.002), (-0.7360, y, z + 0.0080), (-0.6700, y, z + 0.0060), (-0.6440 - k, y, z - 0.030), (-0.6360 - k, y, 0.080), (-0.6350 - k + 0.030 * a, y, 0.045), (-0.6350 - k + 0.032 * a, y, 0.012), (-0.6380 - k, y, -0.040), (-0.6420 - k, y, -0.335)]
    s = loft([sec(y) for y in (0.500, 0.40, 0.33, 0.26, 0.20, 0.12, 0.0, -0.15, -0.30, -0.42, -0.60)], [0, 0.004, 0.030, 0.050, 0.020, 0.014, 0.014, 0.020, 0], 0.012, (0.0, 0.0, 0.1))
    find = lambda y, z, x=-0.632: np.array(s.find((x, y, z)))
    ccw = lambda q: q if area2(q) > 0 else q[::-1]
    zup = 1 if find(-0.1, 0.17)[1] > find(-0.1, -0.1)[1] else -1
    e0, e1 = sorted((find(0.496, 0.0)[0], find(-0.594, 0.0)[0]))
    shape = lambda pts, r: rounded(ccw(np.array([find(*p) for p in pts])), r, True, 7)
    # The cloth field: from the sill's roundness down to the armrest, swinging up in front.
    cloth = shape([(0.150, 0.172), (0.170, 0.115), (0.120, 0.070), (-0.560, 0.062), (-0.570, 0.170)], [0.030, 0.030, 0.030, 0.020, 0.020])
    hold = shape([(0.262, 0.166), (0.262, 0.108), (0.168, 0.104), (0.176, 0.162)], 0.020)
    arm = shape([(0.190, 0.048), (0.190, 0.012), (-0.060, 0.010), (-0.060, 0.050)], 0.010)
    net_at = find(0.365, -0.165)
    net = circle(0.0830, 72) + net_at
    pocket = shape([(0.210, -0.120), (0.150, -0.215), (-0.500, -0.225), (-0.510, -0.110), (0.050, -0.080)], 0.030)
    holes = [Hole(cloth, 0.009, 0.0030, floor="C_Dark"), Hole(hold, 0.017, 0.0015, floor="C_Dark"), Hole(arm, 0.009, 0.0015, floor="C_Dark"), Hole(net, 0.009, 0.0015, floor="C_Dark"), Hole(pocket, 0.030, 0.0060, floor="C_Tunnel", wall="C_LightFine")]
    # The roll under the window is a strip of its own in black, as the corner panel and the dash it runs on to: in the door's light grey the corner looked put together from white boards.
    joint = np.array([find(y, BELT(y) - 0.036, -0.650) for y in np.linspace(0.490, -0.588, 45)])
    joint = joint[np.argsort(joint[:, 0])]
    joint[:, 1] = np.polyval(np.polyfit(joint[:, 0], joint[:, 1], 2), joint[:, 0])      # one easy line: the skin's own corners left a notch in it
    joint = np.r_[[(e0, joint[0, 1])], joint[(joint[:, 0] > e0 + 0.004) & (joint[:, 0] < e1 - 0.004)], [(e1, joint[-1, 1])]]
    window, foot_ = sorted((0.001, s.V - 0.001), key=lambda v: abs(v - find(0.0, BELT(0.0) + 0.006, -0.670)[1]))
    gap = 0.0011 * (1 if window < foot_ else -1)
    roll = ccw(np.r_[[(e0, window), (e1, window)], (joint - (0, gap))[::-1]])
    made = panel(s.lifted(Lift(lambda uv: np.full(len(uv), 0.0012)), wave(0.0004, 0.2, 45)), rounded(roll, 0.0025, True, 3), (), 0.0026, 0.008, 0.012, mat="C_Hard")
    made += panel(s.lifted(wave(0.0006, 0.2, 41)), rounded(ccw(np.r_[joint + (0, gap), [(e1, foot_), (e0, foot_)]]), 0.0025, True, 3), holes, 0.0026, 0.008, 0.013, mat="C_Light")
    # Behind the joint lies felt, not the door's painted steel.
    made += panel(s.lifted(Lift(lambda uv: np.full(len(uv), -0.0045))), ccw(np.r_[joint - (0, 0.006), (joint + (0, 0.006))[::-1]]), (), 0.0004, 0.001, 0.014, mat="C_Dark")
    made += panel(s.lifted(pad(cloth, 0.0032, 0.014), wave(0.0008, 0.12, 42)), offset(cloth, -0.0008), (), 0.0030, 0.006, 0.012, mat="C_Insert")
    # The handle: a dark dish with a silver lever.
    dish = Lift(lambda uv: -0.0120 * smooth(1.25 - np.hypot((uv[:, 0] - hold[:, 0].mean()) / 0.040, (uv[:, 1] - hold[:, 1].mean()) / 0.030)))
    made += panel(s.lifted(dish), offset(hold, -0.0006), (), 0.0014, 0.005, 0.007, mat="C_Small")
    f = s.frame(*find(0.215, 0.135))
    f = shifted(f, spin=0 if f[2, 1] > 0 else 180)
    fw = 1 if f[1, 0] > 0 else -1
    lever = slab(rounded([(-0.034, -0.0090), (0.022, -0.0120), (0.030, 0.0), (0.022, 0.0110), (-0.034, 0.0060)], 0.0055, True, 5), -0.002, 0.0062, 0.0026).mesh(0.0014, "C_Strip")
    made += (lever if fw > 0 else lever.mirror(0)).at(shifted(f, z=-0.0030))
    # The armrest's switch plate.
    sw = panel(s.lifted(Lift(lambda uv: np.full(len(uv), 0.0010))), offset(arm, -0.0006), (), 0.0016, 0.005, 0.009, mat="C_Small")
    for i, (y, sign) in enumerate(((0.118, "up"), (0.085, "up"))):
        q = s.frame(*find(y, 0.030, -0.600), out=0.0012)
        q = shifted(q, spin=0 if q[2, 1] > 0 else 180)
        sw += rocker(0.0250, 0.0160, 6, 0.0035, 0.0010, legend=icon(sign, 0.0050), mat="C_Small").geo.at(q)
    made += sw
    # The loudspeaker: slanting bars.
    bars = [Hole(rounded(ccw(np.array([(net_at[0] + q - 0.0016, net_at[1] - math.sqrt(0.0755 ** 2 - q * q)), (net_at[0] + q + 0.0016, net_at[1] - math.sqrt(0.0755 ** 2 - q * q)), (net_at[0] + q + 0.0016, net_at[1] + math.sqrt(0.0755 ** 2 - q * q)), (net_at[0] + q - 0.0016, net_at[1] + math.sqrt(0.0755 ** 2 - q * q))])), 0.0014, True, 3), 0.004, 0.0005, floor="C_Dark") for q in np.arange(-0.068, 0.0681, 0.0068)]
    made += panel(s.lifted(Lift(lambda uv: np.full(len(uv), 0.0010))), offset(net, -0.0007), bars, 0.0020, 0.005, 0.012, mat="C_LightFine")
    ys = np.arange(-0.59, 0.265, 0.02)
    p = np.stack([np.interp(ys, [-0.60, -0.42, -0.27, 0.28], [-0.728, -0.7330, -0.7385, -0.7410]) + 0.004, ys, [BELT(y) + 0.0070 for y in ys]], 1)
    made += seal(p, (0.25, 0, 1), 0.0045, 0.010)
    # The panel in the window's front corner, where the outer mirror sits: 2 mm over the face of the old model's own box there, its edges bent back round it, its upper one under the pillar's trim. (It stood
    # 5 to 10 mm proud of that box and 25 mm over its rear edge, with a black gap to the pillar: a loose board.)
    face = lambda y, z: -0.6915 + 0.382 * (z - 0.300) - 0.038 * (y - 0.290)
    sail = loft([[(face(y, z), y - lean * 0.157 * (z - 0.260), z) for z in np.linspace(0.226, top_, 6)]
                 for y, top_, lean in ((0.2895, 0.4560, 1.0), (0.330, 0.4210, 0.8), (0.380, 0.3760, 0.6), (0.430, 0.3340, 0.4), (0.480, 0.2900, 0.2), (0.520, 0.2540, 0.0))], 0, 0.010, (0, 0, 0.35)).lifted(wave(0.0004, 0.1, 44))
    made += panel(sail, sail.whole(0.001, 0.003), (), 0.0030, 0.014, 0.010, mat="C_Hard")
    return made


# --- pillars, roof, mirror --------------------------------------------------------------------------------------------------------------------------------------------------------------------
SY = [-0.10, -0.04, 0.02, 0.08, 0.14, 0.20, 0.26, 0.32, 0.38, 0.44, 0.50, 0.56]
SX, SZ = [-0.552, -0.561, -0.574, -0.589, -0.607, -0.621, -0.642, -0.660, -0.676, -0.690, -0.702, -0.708], [0.669, 0.654, 0.632, 0.599, 0.561, 0.516, 0.466, 0.416, 0.364, 0.314, 0.270, 0.246]
WY = [-0.10, -0.03, 0.02, 0.08, 0.13, 0.18, 0.23, 0.28, 0.33, 0.38, 0.43, 0.48, 0.53, 0.58, 0.60]
WX, WZ = [-0.458, -0.468, -0.480, -0.497, -0.512, -0.527, -0.543, -0.559, -0.575, -0.592, -0.608, -0.622, -0.634, -0.635, -0.632], [0.728, 0.718, 0.705, 0.677, 0.650, 0.620, 0.587, 0.553, 0.518, 0.481, 0.444, 0.408, 0.375, 0.351, 0.343]


def post():
    """A slim trim over the line from the windscreen to the side window (the old one, which stood far into the cabin, is gone: OLD_TRIM). Its foot runs steeply down through the dash's skin, so that the
    pillar grows out of the dashboard; cut off above it, or led on under the windscreen, it ended there as a lump of its own."""
    rows = []
    for y in np.arange(0.585, -0.090, -0.0475):
        gx, gz = float(np.interp(y, WY, WX)), float(np.interp(y, WY, WZ))
        sx, sz = float(np.interp(y, SY, SX)), float(np.interp(y, SY, SZ))
        lip = float(np.interp(y, [0.40, 0.54, 0.585], [0.022, 0.0100, 0.0072]))
        g = gz + float(np.interp(y, [0.05, 0.50], [0.012, 0.010]))
        g = min(g, (car.shell.glass_over(gx + lip, y, 0.2) or 9.0))
        t = np.array([sx - gx, sz - gz])
        wide = float(np.linalg.norm(t))
        t = t / wide
        n = np.array([-t[1], t[0]])
        n = n if n[0] > 0 else -n
        at = lambda a, h: np.array([gx, gz]) + t * a + n * h
        ridge = at(float(np.interp(y, [0.015, 0.205, 0.395, 0.585], [0.060, 0.068, 0.084, 0.092])), float(np.interp(y, [-0.08, -0.050, -0.012, 0.03, 0.205, 0.395, 0.585], [0.012, 0.015, 0.019, 0.021, 0.022, 0.023, 0.022])))
        a, b, c = at(0.014, 0.014), at(wide - 0.006, 0.013), at(wide + 0.004, 0.004)
        # One soft curve from edge to edge: over few corners with small roundings it stood there in flat lengthwise bands.
        m, r = 0.42 * a + 0.58 * ridge + n * 0.0016, 0.5 * (ridge + b) + n * 0.0020
        rows.append([(q[0], y, q[1]) for q in ((gx + lip, g - 0.0045), a, m, ridge, r, b, c)])
    # The foot spreads towards the middle as it goes down: its inner flank stands upright, and led straight down along itself it lay in folds, with a black slit in them (0.93).
    first = np.array(rows[0])
    for y, sink, out in ((0.598, 0.020, 0.001), (0.607, 0.052, 0.002), (0.613, 0.095, 0.004), (0.617, 0.145, 0.006)):
        rows.insert(0, [tuple(q) for q in np.c_[first[:, 0] - out + sink * np.array([0.18, 0.08, 0.03, 0, 0, 0, 0]), np.full(7, y), first[:, 2] - sink]])
    radii, toward = (0, 0.016, 0.120, 0.120, 0.080, 0.012, 0), (-0.1, -0.3, 0.3)
    s = loft(rows, list(radii), 0.010, toward)
    # Its back, dark, a millimetre and a half behind it. A face casts no shadow with its back to the sun; there the body alone stood in the light, which from the seat casts the shadow of its coarse
    # stand-in, two to three centimetres off: through the gaps of that the sun drew two shards on the dash at the pillar's foot.
    uv = np.stack(np.meshgrid(s.rows(0, 0.020), s.rows(1, 0.020), indexing="ij"), -1)
    back = strip(s.at(uv.reshape(-1, 2), -0.0015).reshape(*uv.shape[:2], 3), uv=uv, mat="C_Dark").flip()
    return pillar(rows, "C_Post", [np.array(r[-1]) for r in rows if r[-1][1] < 0.310], radii=radii, toward=toward) + joint(s, bare) + back


def joint(s, skin):
    """A black rubber bead where the pillar's foot runs into the dash's skin: both are curved, and the bare line where they meet wandered like a torn edge."""
    uv = np.stack(np.meshgrid(np.arange(0.001, skin.U, 0.002), np.arange(0.001, skin.V, 0.002), indexing="ij"), -1).reshape(-1, 2)
    q = skin.at(uv)
    here = (q[:, 0] < -0.590) & (q[:, 1] > 0.460)
    q, n = q[here], skin.normal(uv[here])
    def out(P):                                                    # how far a point stands out of the skin; where it is not over it, far
        d = P[:, None] - q[None]
        i = (d ** 2).sum(-1).argmin(1)
        d = d[np.arange(len(P)), i]
        h, r = (d * n[i]).sum(1), np.linalg.norm(d, axis=1)
        return np.where((np.abs(h) > 0.85 * r) | (r < 0.003), h, 9.0)
    u, met = np.linspace(0, 0.26, 105), []
    for v in np.linspace(0.004, s.V - 0.003, 70):
        P = s.at(np.stack([u, np.full(len(u), v)], 1))
        h = out(P)
        cross = [i for i in range(len(u) - 1) if h[i] < 0 <= h[i + 1] and (h[i + 1] < 0.02 or h[i] > -0.008)]
        if cross:
            i = cross[-1]
            met.append(P[i] + (P[i + 1] - P[i]) * min(1.0, -h[i] / (h[i + 1] - h[i])))
    met = np.array(met)
    line, k = evenly(met, 0.002), 12
    line = np.vstack([2 * line[0] - line[k:0:-1], line, 2 * line[-1] - line[-2:-k - 2:-1]])      # led on past both ends, or smoothing would pull them in
    w = np.exp(-0.5 * ((np.arange(len(line))[:, None] - np.arange(len(line))[None]) * 0.002 / 0.007) ** 2)
    line = np.einsum("ij,ja->ia", w / w.sum(1, keepdims=True), line)[k - 4:4 - k]
    print("[cabin] the pillar's joint:", len(met), "of 70 points, the bead within", (near(met, line)[0].max() * 1000).round(1), "mm of it, from", met[0].round(3), "to", met[-1].round(3))
    return pipe(line[::2], 0.0036, 10, mat="C_Rubber")


def roof():
    G = np.stack(np.meshgrid(np.linspace(XC - 0.482, XC + 0.482, 31), np.linspace(-1.55, 0.010, 40), indexing="ij"), -1)
    G = np.concatenate([G, np.full(G.shape[:2] + (1,), 0.55)], -1)
    s = car.shell.lining(G, (0, 0, 1), 0.010, far=0.5, toward=(0, -0.4, 0.0)).lifted(wave(0.0012, 0.25, 61))
    car.add("Cabin_Roof", s.sheet(0.030, "C_Lining"), 0.035)
    rows = []
    for x in np.linspace(-0.500, 0.500, 23):
        a = abs(x)
        y, z = float(np.interp(a, [0, 0.31, 0.41, 0.51], [0.067, 0.061, 0.056, 0.088])), float(np.interp(a, [0, 0.31, 0.41, 0.51], [0.709, 0.706, 0.702, 0.672]))
        rows.append([(XC + x, y + 0.028, z - 0.022), (XC + x, y + 0.022, z - 0.034), (XC + x, y - 0.030, z - 0.026), (XC + x, y - 0.084, z - 0.024), (XC + x, y - 0.100, z + 0.030)])
    h = loft(rows, [0, 0.006, 0.030, 0.012, 0], 0.012, (0, -0.4, 0.2)).lifted(wave(0.0006, 0.2, 62))
    car.add("Cabin_Roof", panel(h, h.whole(0.001, 0.003), (), 0.0015, 0.004, 0.016, mat="C_Lining"))
    for s_ in (-1, 1):
        rows = []
        for y in np.linspace(-0.005, -0.620, 16):                 # it begins above and behind the picture's corner
            x, z = float(np.interp(y, [-0.62, -0.34, -0.22, -0.10, 0.02, 0.08], [-0.533, -0.535, -0.540, -0.552, -0.574, -0.589])), float(np.interp(y, [-0.62, -0.34, -0.22, -0.10, 0.02, 0.08], [0.700, 0.697, 0.686, 0.669, 0.632, 0.599]))
            rows.append([(XC + s_ * (-(x - XC) - 0.112), y, z + 0.060), (XC + s_ * (-(x - XC) - 0.100), y, z + 0.013), (XC + s_ * (-(x - XC) - 0.056), y, z + 0.003), (XC + s_ * (-(x - XC) - 0.017), y, z - 0.020), (XC + s_ * (-(x - XC) - 0.004), y, z - 0.012)])
        r = loft(rows, [0, 0.008, 0.030, 0.006, 0], 0.012, (0, -0.3, 0.3)).lifted(wave(0.0005, 0.2, 63))
        car.add("Cabin_Roof", panel(r, r.whole(0.001, 0.003), (), 0.0015, 0.004, 0.016, mat="C_Lining"))
        car.add("Cabin_Roof", seal(np.array([q[4] for q in rows]), (-s_ * 0.55, 0, -0.8), 0.0060, 0.008))
        b = loft([[(XC + s_ * q, y, z) for q, y in ((0.668 - k, -0.470), (0.640 - k, -0.480), (0.640 - k, -0.560), (0.668 - k, -0.590))] for z, k in ((-0.33, 0.0), (0.0, 0.0), (0.24, 0.006), (0.45, 0.060), (0.68, 0.135))], [0, 0.014, 0.014, 0], 0.02, (0, -0.3, 0.2)).lifted(wave(0.0006, 0.2, 64))
        car.add("Cabin_Roof", facing(b.sheet(0.02, "C_LightFine"), (-s_, 0, 0)))
    for s_ in (-1, 1):                                       # the visors, folded up
        visor_under(car, "Cabin_Roof", XC + s_ * 0.105, XC + s_ * 0.440, -0.140, 0.008, 0.016, seed=35 + s_)


def rear_mirror():
    at = np.array([0.006, 0.090, 0.6250])
    M = frame(at, unit(car.eye - at) * 0.90 + unit((0, -1, 0.02)))
    foot = np.array([XC, 0.105, 0])
    foot[2] = (car.shell.glass_over(foot[0], foot[1]) or 0.690) - 0.0005
    q = into(M, foot + (0, -0.004, -0.018))
    shape = rounded([(-0.108, -0.026), (0.108, -0.026), (0.114, 0.026), (-0.114, 0.026)], 0.016, True, 8)
    body, glass = mirror(evenly(shape, 0.004, True), 0.032, 0.0036, 0.0018, [(0.0, 0.004, -0.026), (0.0, 0.012, -0.038), tuple(q)], 0.0065, 0.0110, 0.0190, mat="C_Small")
    lever = plate(box2(0.013, 0.018, 0.004), 0.0050, 0.0015, mat="C_Small").at(shifted(M, 0.0, -0.0315, -0.012, nod=10))
    car.add("Cabin_Mirror", body.at(M) + lever, 0.01)
    car.glass(shifted(M, z=0.0002), glass)


def floor():
    z = -0.335
    for s_ in (-1, 1):
        prof = [(-0.70, z), (0.34, z), (0.50, z + 0.045), (0.610, z + 0.200), (0.625, 0.06)]
        w = loft([[(XC + s_ * a, y, zz) for y, zz in prof] for a in (0.085, 0.28, 0.46, 0.635)], [0, 0.05, 0.05, 0.03, 0], 0.03, (s_ * 0.35, -1.0, 1.5)).lifted(wave(0.0025, 0.16, 81))
        car.add("Cabin_Floor", w.sheet(0.022, "C_Carpet"))
        o = w.drop([(XC + s_ * a, y, 0.2) for a, y in ((0.150, 0.440), (0.150, -0.060), (0.570, -0.060), (0.590, 0.360), (0.510, 0.440))], (0, 0, -1))
        o = rounded(o if area2(o) > 0 else o[::-1], 0.035, True, 7)
        car.add("Cabin_Floor", panel(w.lifted(wave(0.0020, 0.14, 82), Lift(lambda uv: np.full(len(uv), 0.0070))), o, (), 0.0030, 0.007, 0.022, mat="C_Carpet"))
        sill = loft([[(XC + s_ * 0.622, y, z - 0.004), (XC + s_ * 0.632, y, z + 0.080), (XC + s_ * 0.690, y, z + 0.090)] for y in (0.60, 0.2, -0.2, -0.62)], [0, 0.02, 0], 0.03, (0, -0.2, 1.0))
        car.add("Cabin_Floor", sill.sheet(0.022, "C_LightFine"))
    for x, w, h, y, zz in ((X - 0.095, 0.052, 0.050, 0.440, -0.190), (X + 0.010, 0.056, 0.050, 0.440, -0.190), (X + 0.100, 0.042, 0.090, 0.460, -0.210)):
        ribs = [groove(np.array([(-w * 0.42, b), (w * 0.42, b)]), 0.0015, 0.0012) for b in np.arange(-h / 2 + 0.010, h / 2 - 0.006, 0.0085)]
        car.add("Cabin_Floor", panel(Plane(np.eye(4), ribs), box2(w, h, 0.007, 5), (), 0.0020, 0.008, 0.006, mat="C_Rubber").at(frame((x, y, zz), (0, -0.80, 0.60))) + pipe(np.array([(x, y + 0.006, zz), (x, y + 0.055, zz + 0.10), (x, y + 0.075, zz + 0.20)]), 0.006, 12, mat="C_Small"))


def rear():
    """The old model's rear bench, side trims and shelf: good shapes, now in cloth and plastic."""
    for parts, mat in (((55, 134, 160, 57, 136, 163, 77, 137, 164), "C_Cloth"), ((99, 141, 166), "C_ClothSide")):
        car.add("Cabin_Floor", smooth_box(old.part(*parts, mat=mat)))
    for n in (30, 213):
        car.add("Cabin_Floor", smooth_box(old.part(n, mat="C_Light", where=lambda M: M[:, 1] < -0.50)))
    car.add("Cabin_Floor", smooth_box(old.part(58, mat="C_Carpet")))


dash()
lower()
car.add("Cabin_Dash", both(corners()), 0.016)
car.add("Cabin_Dash", border())
hood_, deep_ = hood(opening(), L, shifted(F, z=0.004), lip=(0.0140, 0.0150, 0.0110), mid=((0.0135, 0.090, 0.002), (0.028, 0.045, 0.0), (0.0130, 0.010, 0.0)), far=((0.006, 0.230, -0.045), (0.050, 0.130, -0.030), (0.0230, 0.030, -0.030)),
                    radii=(0, 0.0040, 0.0110, 0.050, 0), shrink=(0.970, 0.94), outer="C_Skin", seed=3)
car.add("Cabin_Dash", hood_)
instruments(deep_)
tower()
column()
car.steering(W, wheel())
car.add("Cabin_Roof", both(post()), 0.015)
rear_mirror()
if "stage1" not in sys.argv:
    console()
    left = door()
    car.add("Cabin_Door_L", left, 0.02)
    car.add("Cabin_Door_R", left.mirror(0, XC), 0.02)
    roof()
    for x0 in (-0.340, 0.365):
        car.add("Cabin_Seats", seat(car, x0, 15, "C_Cloth", "C_ClothSide", "C_Hard", foot=(-0.300, -0.115), height=0.58, head_at=0.655, base=-0.325, bolster=0.85), 0.03)
    floor()
    rear()
car.sees({"revs": (shifted(F, *REVS_AT), R), "speed": (shifted(F, *SPEED_AT), R), "display": (shifted(F, 0, 0.016), 0.022)})
if "slice" in sys.argv:
    car.slice(x=X, name="new", low=(-0.75, -0.45), high=(0.95, 0.85))
    car.slice(x=0.03, name="new_middle", low=(-0.75, -0.45), high=(0.95, 0.85))
    car.slice(y=0.10, name="new_doors", low=(-0.95, -0.45), high=(0.95, 0.85))
    car.slice(z=0.20, name="new_plan", low=(-0.95, -0.8), high=(0.95, 0.9))
sizes(car, Dash=0.016, Console=0.018, Door_L=0.025, Door_R=0.025, Seats=0.034, Roof=0.032, Floor=0.040)
car.finish(occlusion=not QUICK, to=TO)
