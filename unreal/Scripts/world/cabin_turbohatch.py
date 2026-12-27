"""The turbohatch's cabin (VW Golf IV R32, 2002-04), measured off four photographs of right-hand-drive cars whose cameras and points were solved together (2 px): the places below are the
real dash's, mirrored for left-hand drive; the instruments keep their order.

blender --background --factory-startup --python cabin_turbohatch.py [-- quick]     (quick: no occlusion)"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cabin_lib import *  # noqa: E402,F403
from cabin_tuck import tuck  # noqa: E402
from cars_join import NEARER  # noqa: E402

QUICK = "quick" in sys.argv
car = start("turbohatch")
_put = car.add


def _own_size(node, geo, size=0.015, angle=42.0):
    """car.add() cuts a whole part to the finest size any of its pieces asked for; here every piece is cut to its own (half the triangles)."""
    return _put(node, geo.split(size), 1.0, angle)


car.add = _own_size
X = -0.332                                                     # the driver's middle
car.seat(eye=(X, -0.270, 0.500))
car.drop(node="^Seat_|^Inner_|^Wheel_Steering|Cube\\.065")
# The inner faces of the old door frame that stood before the new pillar trims (found by rays from the driver's eyes; none is seen from outside): the middles of the left one's triangles, the right
# one's lie a millimetre nearer to the car's middle.
OLD_FRAME = [
    (-0.7296, 0.3979, 0.2647), (-0.7242, 0.3823, 0.2907), (-0.7118, 0.3936, 0.2655), (-0.7078, 0.3782, 0.2899), (-0.6779, 0.3279, 0.3436), (-0.6726, 0.5074, 0.3), (-0.6697, 0.2907, 0.3752), (-0.6613, 0.4751, 0.3229),
    (-0.6567, 0.4588, 0.3371), (-0.6416, 0.4127, 0.3691), (-0.6333, 0.2173, 0.4322), (-0.6309, 0.3828, 0.3865), (-0.6246, 0.178, 0.4607), (-0.6115, 0.1043, 0.5111), (-0.6098, 0.3155, 0.435), (-0.6069, 0.0702, 0.5329),
    (-0.5963, 0.278, 0.4565), (-0.5884, 0.1071, 0.508), (-0.5837, 0.0725, 0.5298), (-0.5807, 0.0093, 0.5656), (-0.5724, 0.2033, 0.5082), (-0.5584, 0.1661, 0.5281), (-0.5565, -0.0179, 0.5778), (-0.5548, 0.011, 0.5637),
    (-0.5374, 0.0962, 0.5735), (-0.5371, -0.0761, 0.5994), (-0.5317, 0.0636, 0.5977), (-0.526, 0.0635, 0.5887), (-0.5134, 0.0037, 0.6225)]
for x_, y_, z_ in OLD_FRAME:
    for m_ in (x_, -x_ - 0.0010):
        car.drop(node="Doors\\.011_Paint2_0", low=(m_ - 0.0009, y_ - 0.0006, z_ - 0.0006), high=(m_ + 0.0009, y_ + 0.0006, z_ + 0.0006))

car.material("C_Skin", "softskin", 0.034, rough=1.04)
car.material("C_Lower", "softskin", 0.031, rough=1.10)
car.material("C_Pad", "plastic_coarse", 0.032, bump=0.55, rough=0.96)
car.material("C_Plastic", "plastic_fine", 0.031, bump=0.45)
car.material("C_Frame", "plastic_fine", 0.034, rough=0.93, bump=0.35)
car.material("C_Tunnel", "plastic_fine", 0.030, rough=1.22, bump=0.6)
car.material("C_Wheel", "leather_wheel", 0.031, rough=0.93, bump=0.72)
car.material("C_Gloss", "gloss_black", 0.030)
car.material("C_Alu", "metal_brushed", (0.60, 0.61, 0.62), rough=1.08)
car.material("C_Satin", "metal_satin", (0.52, 0.53, 0.54), rough=0.95)
car.material("C_Ring", "metal_satin", (0.60, 0.61, 0.62), rough=0.62)
car.material("C_Seat", "leather_seat", 0.032)
car.material("C_Hide", "leather_fine", 0.031)
car.material("C_Lining", "lining_cloth", (0.46, 0.455, 0.44))
car.material("C_Visor", "vinyl", (0.395, 0.385, 0.365), rough=0.96, specular=0.32)
car.material("C_Trim", "plastic_fine", (0.40, 0.395, 0.38), rough=1.10, bump=1.4, size=2.4)
car.material("C_Post", "lining_cloth", (0.40, 0.395, 0.38), bump=1.3)            # the pillars wear the headlining's thin cloth
car.material("C_Carpet", "carpet", 0.034)
car.material("C_Thread", "thread", (0.26, 0.26, 0.27))
car.material("C_Belt", "cloth_a", 0.040, fuzz=0.1)
car.material("C_Cap", "plain", (0.74, 0.74, 0.73), rough=0.38, lit=(0.05, 0.09, 0.30))
car.material("C_Needle", "plain", (0.58, 0.050, 0.032), rough=0.42, lit=(0.62, 0.10, 0.06))
car.material("C_Legend", "plain", (0.62, 0.62, 0.60), rough=0.55, lit=(0.22, 0.03, 0.02))
car.material("C_Black", "plain", 0.014, rough=1.0, specular=0.06)                    # what must stay black in the sun

O = np.array([0.0, 0.318, 0.210])                              # the dash's own origin: the upper edge of the row of keys in the car's middle
on = lambda x, y, z: O + (x, y, z)


def smooth(t):
    t = np.clip(t, 0, 1)
    return t * t * (3 - 2 * t)


ease = lambda x, a, b: smooth((np.asarray(x, float) - a) / (b - a))


def curve(points, step=0.002):
    """A smooth function through (x, value ...) points with rising x."""
    p = spline(np.asarray(points, float), step)
    p = p[np.r_[True, np.diff(np.maximum.accumulate(p[:, 0])) > 1e-9]]
    return lambda x: np.array([np.interp(x, p[:, 0], p[:, k]) for k in range(1, p.shape[1])])


def bulb(path, up, r=0.0065, flange=0.010, step=0.010, mat="C_Rubber"):
    """cabin_lib.seal() with an up direction a point (there the path is cut anew, the directions are not)."""
    p, u = np.asarray(path, float), np.broadcast_to(np.asarray(up, float), np.shape(path))
    s = lengths(p)
    t = np.linspace(0, s[-1], max(2, round(s[-1] / step)) + 1)
    pick = lambda q: np.stack([np.interp(t, s, q[:, k]) for k in range(3)], 1)
    a = np.radians(np.linspace(-60, 240, 15))
    return sweep(pick(p), np.vstack([np.stack([r * np.cos(a), r * np.sin(a)], 1), [(-r * 0.62, -r - flange), (r * 0.62, -r - flange)]]), up=pick(u), mat=mat)


ccw = lambda o: o if area2(o) > 0 else o[::-1]


def both(sheet, by):
    """A sheet one sees from both sides: its back is a second one a little way behind it (in one place their normals would cancel each other, before it they would shade each other)."""
    p, by = sheet.P[sheet.T], np.asarray(by, float)
    ahead = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]).sum(0) @ by > 0
    return sheet + sheet.flip().move(*(-by if ahead else by))


def within(points, s, gap=0.004, what="body"):
    """Rows of points (k, m, 3) moved in where they would stand out of the car's own skin on their side (or come nearer to its outside than gap); the move runs out softly along the rows."""
    q = np.array(points, float)
    rows = q.reshape(len(q), -1, 3)
    d = np.zeros(rows.shape[:2])
    for i in np.ndindex(d.shape):
        x, y, z = rows[i]
        hit = car.shell.ray((s * 1.2, y, z), (-s, 0, 0), what, True)
        if hit and abs(x) - 0.040 < s * hit[1][0] < abs(x) + gap:
            d[i] = abs(x) + gap - s * hit[1][0]
    wide = np.pad(d, ((3, 3), (0, 0)), mode="edge")
    wide = np.max([np.roll(wide, k, 0) for k in range(-3, 4)], 0)
    for _ in range(4):
        wide = 0.25 * np.roll(wide, 1, 0) + 0.5 * wide + 0.25 * np.roll(wide, -1, 0)
    rows[..., 0] -= s * np.maximum(wide[3:-3], d)
    return q


# --- where the dash runs -------------------------------------------------------------------------------------------------------------------------------------------------------
C30 = math.tan(math.radians(30))
P = frame(O, (0, -math.cos(math.radians(30)), 0.5))            # the middle panel's plane: x from the car's middle, y up from the row of keys
S = frame(on(0, -0.018, -0.050), (0, -math.cos(math.radians(4.6)), math.sin(math.radians(4.6))))      # the stack's plane, y from its upper edge
W = frame(on(X, -0.155, 0.013), (0, -math.cos(math.radians(23)), math.sin(math.radians(23))))         # the wheel's hub
D = frame(on(X, 0.1165, 0.0155), (0, -math.cos(math.radians(23)), math.sin(math.radians(23))))        # the instruments' plate, its middle between the two big dials
_h = lambda s: np.array([s * 0.34202, 0.93969, 0.0])           # the end panels look 20 degrees inwards and 26 up
END = {s: frame(on(s * 0.545, 0.003, 0.005), -_h(s) * math.cos(math.radians(26)) + np.array([0, 0, math.sin(math.radians(26))])) for s in (-1, 1)}
end_y = lambda x, z: 0.003 - 0.364 * (abs(x) - 0.545) + 0.519 * (z - 0.005)      # that plane as the dash's y

# The hood's lip over the instruments: across from the driver's middle, back, up.
LIP = curve([(-0.205, 0.028, 0.040), (-0.192, 0.025, 0.050), (-0.178, 0.025, 0.064), (-0.150, 0.030, 0.086), (-0.110, 0.039, 0.110), (-0.067, 0.046, 0.127), (-0.028, 0.050, 0.137), (0.020, 0.052, 0.1435), (0.070, 0.052, 0.1455),
             (0.118, 0.050, 0.1405), (0.145, 0.046, 0.128), (0.162, 0.043, 0.108), (0.174, 0.041, 0.088), (0.188, 0.0405, 0.074), (0.205, 0.0404, 0.070)])
LOW = curve([(-0.70, -0.078), (-0.645, -0.078), (-0.622, -0.086), (-0.606, -0.098), (-0.590, -0.105), (-0.570, -0.108), (-0.550, -0.105), (-0.534, -0.097), (-0.518, -0.085), (-0.500, -0.077), (-0.420, -0.071), (-0.300, -0.064), (-0.200, -0.052),
             (-0.150, -0.045), (0.0, -0.044), (0.35, -0.044), (0.70, -0.046)])
_ys = np.arange(0.40, 0.69, 0.008)
_xs = np.linspace(-0.64, 0.64, 33)


def _foot(x):
    h = np.array([car.shell.glass_over(x, y) or np.nan for y in _ys])
    k = ~np.isnan(h)
    return float(np.interp(-0.306, -h[k], _ys[k])) if k.sum() > 2 else np.nan


_feet = np.array([_foot(x) for x in _xs])
_feet = np.interp(_xs, _xs[~np.isnan(_feet)], _feet[~np.isnan(_feet)])
foot = lambda x: float(np.interp(x, _xs, _feet) - 1.0 * max(abs(x) - 0.64, 0))            # where the windscreen comes down to the dash


def face_y(x, z):
    e = float(ease(abs(x), 0.478, 0.522))
    return (1 - e) * C30 * z + e * end_y(x, z)


def section(x):
    """The dash's cross-section at x: under the roll, its lower edge, the front's upper edge (the hood's lip before the driver), the crest, the glass."""
    u, zb = x - X, float(LOW(x)[0])
    e = float(ease(abs(x), 0.44, 0.535))
    z2 = 0.070 - 0.028 * e
    y2, r2 = face_y(x, z2), 0.022 + 0.020 * float(ease(x, 0.15, 0.22) * (1 - ease(x, 0.40, 0.48))) - 0.004 * e
    z3, y3 = 0.102 - 0.036 * float(ease(abs(x), 0.32, 0.61)), y2 + 0.075
    if -0.205 < u < 0.205:
        y2, z2 = LIP(u)
        near = float(ease(u, -0.205, -0.170) * (1 - ease(u, 0.165, 0.200)))
        r2 = r2 + (0.0105 - r2) * near
        z3, y3 = max(z3, z2 - 0.004 - 0.02 * (1 - near) * 0), y2 + 0.075 + 0.012 * near
    yb = face_y(x, zb)
    return [on(x, yb + 0.030, zb - 0.004), on(x, yb, zb), on(x, y2, z2), on(x, y3, z3), (x, foot(x) + 0.004, O[2] + 0.086)], [0, 0.0095, r2, 0.085, 0]


def round_end(made, xs, r=0.016, keep=1):
    """The ends of a run of cross-sections (points, radii) turned round a corner of radius r towards the front of the car; the last `keep` points (at the glass, underneath) stay."""
    out = list(made)
    for s in (-1, 1):
        if abs(xs[0 if s < 0 else -1]) < 0.6:
            continue
        pts, radii = made[0 if s < 0 else -1]
        for a in np.radians((18, 36, 54, 72, 90)):
            q = [(p[0] + s * r * math.sin(a), p[1] + (r * (1 - math.cos(a)) if i < len(pts) - keep else 0), p[2]) for i, p in enumerate(pts)]
            out = [(q, radii)] + out if s < 0 else out + [(q, radii)]
        q = [(p[0] + s * r, p[1] + (r + 0.05 if i < len(pts) - keep else 0), p[2]) for i, p in enumerate(pts)]
        out = [(q, radii)] + out if s < 0 else out + [(q, radii)]
    return out


def dash_skin():
    xs = np.unique(np.round(np.r_[np.linspace(-0.662, -0.52, 24), np.linspace(-0.516, -0.40, 26), np.linspace(-0.392, -0.20, 24), np.linspace(-0.196, -0.120, 24), np.linspace(-0.11, 0.42, 26), np.linspace(0.43, 0.662, 23)], 4))
    made = round_end([section(x) for x in xs], xs)
    return loft([m[0] for m in made], np.array([m[1] for m in made]), 0.007, ABOVE, smooth=False).lifted(wave(0.0005, 0.17, 1), wave(0.0002, 0.05, 7))


# The opening for the instruments on the dash's front: (across from the driver's middle, up).
MOUTH = [(-0.110, -0.047), (0.118, -0.047), (0.156, -0.034), (0.1705, 0.000), (0.1705, 0.052), (0.1625, 0.084), (0.1480, 0.110), (0.1190, 0.1290), (0.070, 0.1355), (0.020, 0.1335), (-0.028, 0.1270), (-0.067, 0.1170), (-0.110, 0.1000), (-0.150, 0.0755), (-0.1735, 0.0510),
         (-0.1810, 0.0270), (-0.1740, 0.0000), (-0.1560, -0.0300)]


def mouth_places():
    """The opening's edge in the car, evenly: on the straight front between the dash's lower edge and the hood's lip."""
    o = evenly(rounded(np.array(MOUTH), 0.030, True, 5), 0.0045, True)
    out = []
    for u, z in o:
        x = X + u
        zb, (y2, z2) = float(LOW(x)[0]), LIP(np.clip(u, -0.205, 0.205))
        t = np.clip((z - zb) / (z2 - zb), 0, 1)
        yb = face_y(x, zb)
        out.append(on(x, yb + (y2 - yb) * t, z))
    return np.array(out)


# --- the middle panel, the end panels: frames with vents, keys, wheels --------------------------------------------------------------------------------------------------------------
def thumb(length, width=0.0080, r=0.0125, mark=0.35, level=False):
    """A thumbwheel let into its slot: the upright one turns away from the driver above and below; level: a lying one."""
    w = lathe(bent([(r, -width / 2), (r, width / 2), (r - 0.002, width / 2)], 0.0005, 3), 60, mat="C_Plastic", wobble=lambda a, rr, z: rr - 0.00035 * (0.5 + 0.5 * np.cos(46 * a)) * (rr > r * 0.98))
    line = lathe([(r + 0.0001, -width * 0.46), (r + 0.0001, width * 0.46)], 60, 90 + 57 * mark - 2.6, 90 + 57 * mark + 2.6, mat="C_Legend").turn(-90)
    g = (w + line).turn(90, (0, 1, 0)).scale(1, length / (2 * r), 1).move(0, 0, -r + 0.0030)
    h = Hole(box2(width + 0.0012, length, 0.0012), 0.010, 0.0006, "C_Dark")
    if level:
        return Fitting(g.turn(90), Hole(box2(length, width + 0.0012, 0.0020), 0.010, 0.0006, "C_Dark"))
    return Fitting(g, h)


def key(o, legend=None, well=None, seed=0, sunk=0.0016):
    """A push key of the row: a flat square face with a hollow for the finger, its print in the hollow."""
    o = np.asarray(o, float)
    c = (o.min(0) + o.max(0)) / 2
    well = well if well is not None else rect(c[0] - 0.0172, c[1] - 0.0088, c[0] + 0.0172, c[1] + 0.0088, 0.0030)
    d = lambda uv: -0.0013 * smooth(np.where(inside(uv, well), near(uv, np.asarray(well), True)[0], 0) / 0.0022)
    s = Plane(shifted(P, z=0.0006), [Lift(d, lines=[(well, True, (0.0, 0.0011, 0.0022))])])
    g = panel(s, o, (), 0.0009, 0.006, 0.006, mat="C_Plastic").shift_uv(0.013 * seed, 0.021 * seed)
    if legend is not None:
        g = g + legend.move(c[0], c[1], -0.0013 + 0.0006).at(P)
    return g


def middle_panel():
    o = rounded([(-0.1195, -0.0345), (0.1195, -0.0345), (0.1240, 0.0635), (-0.1240, 0.0635)], [0.0060, 0.0060, 0.0085, 0.0085], True, 7)
    A = Plane(shifted(P, z=0.0012), [wave(0.00012, 0.08, 4)])
    air = lambda seed: vent(0.1030, 0.0470, 4, 0.045, tilt=-6, uprights=5, swing=5, frame_w=0.0014, proud=0.0005, corner=0.0046, chord=0.0150, thick=0.0021, tab=False, mat="C_Frame", vane="C_Plastic", seed=seed)
    placed = [(air(3), -0.0695, 0.0362), (air(4), 0.0695, 0.0362)]
    placed += [(thumb(0.0330, mark=-0.42), s * 0.0076, 0.0355) for s in (-1, 1)] + [(thumb(0.0300, 0.0044, 0.0140, m, True), s * 0.0690, 0.0070) for s, m in ((-1, 0.30), (1, -0.25))]
    pair_l = rect(-0.1190, -0.0290, -0.0305, 0.0004, 0.0040)
    pair_r, one = rect(0.0305, -0.0290, 0.1190, 0.0004, 0.0040), rect(-0.0228, -0.0290, 0.0228, 0.0004, 0.0040)
    holes, things = fit(A, placed)
    g = panel(A, o, holes + [Hole(q, 0.007, 0.0007, "C_Dark") for q in (pair_l, pair_r, one)], 0.0013, 0.006, 0.010, mat="C_Frame") + things
    in_ = lambda q: offset(q, -0.0006)
    hot = icon("seat", 0.0062).tint(1, 0.32, 0.25)
    for s in (-1, 1):                                                                   # the seats' heating: a small wheel in the key
        q = rect(-0.1190, -0.0290, -0.0762, 0.0004, 0.0036) if s < 0 else rect(0.0762, -0.0290, 0.1190, 0.0004, 0.0036)
        c = -0.0976 if s < 0 else 0.0976
        g = g + key(in_(q), hot.move(0.0098, 0), seed=1 + s)
        g = g + thumb(0.0160, 0.0150, 0.0100, 5.0).geo.move(c - 0.0060, -0.0143, 0.0002).at(P) + text("0", 0.0026, "GOTHICB").move(c - 0.0060, -0.0143, 0.0036).at(P)
    g = g + key(in_(rect(-0.0756, -0.0290, -0.0305, 0.0004, 0.0036)), text("ESP", 0.0036, "GOTHICB").tint(1, 0.55, 0.5), seed=3)
    g = g + key(in_(one), icon("hazard", 0.0118, width=0.0013).tint(1, 0.07, 0.05) + icon("hazard", 0.0062, width=0.0008).tint(1, 0.07, 0.05).move(0, -0.0006, 0.00002), seed=4)
    g = g + key(in_(rect(0.0305, -0.0290, 0.0756, 0.0004, 0.0036)), icon("rear", 0.0066), seed=5)
    marks = Geo.join([(text("0", 0.0032, "GOTHICB").move(s * 0.0076, 0.0572) + icon("up", 0.0040).move(s * 0.0076, 0.0138)).at(A.frame(0, 0)) for s in (-1, 1)])
    car.add("Cabin_Dash", g + marks, 0.022)
    return offset(o, 0.0009)


LAMP = np.array([0.0270, -0.0695])                                          # the light switch on the left end panel: outwards, up


def end_outline(s):
    if s < 0:
        a = np.radians(np.linspace(-14, -168, 30))
        round_ = LAMP + 0.0405 * np.stack([np.cos(a), np.sin(a)], 1)
        t = np.vstack([rounded([(-0.0165, -0.0720), (-0.0205, 0.0275), (0.0960, 0.0275), (0.0985, -0.0760)], [0.0, 0.0085, 0.0090, 0.0060], False, 7), [(0.0690, -0.0770)], round_, [(-0.0150, -0.0775)]])
    else:
        t = rounded([(-0.0190, -0.0330), (-0.0205, 0.0275), (0.0960, 0.0275), (0.0975, -0.0330)], [0.0060, 0.0085, 0.0090, 0.0060], True, 7)
    return ccw(t * (s, 1))


def light_switch(s):
    """The rotary switch: a flat dark ring with its signs, a round knob with a bar across it, turned to dipped light."""
    r = 0.0335
    ring = lathe(bent([(r, -0.001), (r, 0.0022), (r - 0.0012, 0.0030), (0.0205, 0.0022), (0.0205, -0.002)], [0, 0.0008, 0.0008, 0.0006, 0], 4), 120, mat="C_Plastic")
    hoop = lathe(bent([(0.0355, 0.0004), (0.0352, 0.0020), (0.0337, 0.0020), (0.0336, 0.0)], 0.0005, 3), 120, mat="C_Gloss")
    turn = 38 * s
    dish = lathe(bent([(0.0199, -0.002), (0.0199, 0.0034), (0.0188, 0.0046), (0.0, 0.0036)], [0, 0.0010, 0.0014, 0], 5), 96, mat="C_Plastic")
    bar_ = taper(box2(0.0135, 0.0385, 0.0042, 5), box2(0.0085, 0.0365, 0.0036, 5), 0.0125, 0.0014, mat="C_Plastic").move(0, 0, 0.0032)
    edge_ = block(0.0010, 0.0330, 0.0004, 0.0003, 0.0002, mat="C_Satin").move(-0.0033, 0, 0.0155) + block(0.0016, 0.0075, 0.0004, 0.0004, 0.0002, mat="C_Legend").move(0.0018, 0.0128, 0.0155)
    signs = Geo.join([icon(n, h).move(27.0e-3 * math.sin(math.radians(a)) * s, 27.0e-3 * math.cos(math.radians(a)), 0.0027) for n, h, a in (("dip", 0.0052, 26), ("lamp", 0.0056, -4), ("fog", 0.0056, -116))]
                     + [text("0", 0.0048, "GOTHICB").move(-27.0e-3 * math.sin(math.radians(34)) * s, 27.0e-3 * math.cos(math.radians(34)), 0.0027)])
    return ring + hoop + (dish + bar_ + edge_).turn(-turn) + signs + icon("lamp", 0.0058).move(0.0060 * s, -0.0135, 0.0050)


def end_panel(s):
    """s = -1: the driver's, with the light switch and the dimmer; 1: the passenger's, a vent alone."""
    F = END[s]
    o = end_outline(s)
    A = Plane(shifted(F, z=0.0012), [wave(0.00012, 0.08, 8 + s)])
    air = vent(0.0915, 0.0465, 4, 0.045, tilt=-6, uprights=5, swing=-6 * s, frame_w=0.0014, proud=0.0005, corner=0.0046, chord=0.0150, thick=0.0021, tab=False, mat="C_Frame", vane="C_Plastic", seed=20 + s)
    placed = [(air, s * 0.0450, -0.0005), (thumb(0.0330, mark=-0.40), -s * 0.0108, -0.0015)]
    holes = []
    if s < 0:
        placed.append((thumb(0.0310, 0.0044, 0.0140, 0.3, True), s * 0.0455, -0.0310))
        holes = [Hole(circle(0.0357, 120, s * LAMP[0], LAMP[1]), 0.0030, 0.0008, "C_Dark"), Hole(rect(-0.0915, -0.0720, -0.0655, -0.0385, 0.0045), 0.0030, 0.0012, "C_Plastic")]
    more, things = fit(A, placed)
    g = panel(A, o, more + holes, 0.0013, 0.006, 0.010, mat="C_Frame") + things
    g = g + (text("0", 0.0032, "GOTHICB").move(-s * 0.0108, 0.0195) + icon("up", 0.0040).move(-s * 0.0108, -0.0222)).at(A.frame(0, 0))
    if s < 0:
        g = g + light_switch(s).move(s * LAMP[0], LAMP[1], 0.0002).at(F)
        dim = panel(Plane(shifted(F, -0.0785, -0.0552, -0.0014)), box2(0.0205, 0.0255, 0.0020), [Hole(box2(0.0170, 0.0220, 0.0012), 0.008, 0.0006, "C_Dark")], 0.0008, 0.003, mat="C_Plastic")
        g = g + dim + (thumb(0.0215, 0.0165, 0.0140, 0.5).geo.move(-0.0785, -0.0552, -0.0008) + icon("lamp", 0.0048).move(-0.0755, -0.0560, 0.0024)).at(F)
    car.add("Cabin_Dash", g, 0.022)
    return offset(o, 0.0009)


def dash():
    skin = dash_skin()
    lay = lambda F, o: np.array([skin.find(q) for q in F[:3, 3] + o[:, :1] * F[:3, 0] + o[:, 1:] * F[:3, 1]])
    cut = [Hole(ccw(lay(P, dense(middle_panel(), 0.012, True))), 0.008, 0.0013)]
    cut += [Hole(ccw(lay(END[s], dense(end_panel(s), 0.012, True))), 0.008, 0.0013) for s in (-1, 1)]
    rim_ = mouth_places()
    cut.append(Hole(ccw(np.array([skin.find(q) for q in rim_])), 0.006, 0.0032))
    # The passenger's airbag: a lid of its own with a fine gap round it, the oval with its word.
    at = lambda x, z=None, y=None: skin.find(on(x, face_y(x, z), z) if z is not None else on(x, y, 0.101))
    lid = ccw(rounded(np.array([at(0.176, -0.0300), at(0.462, -0.0300), at(0.450, y=0.128), at(0.184, y=0.128)]), 0.013, True, 7))
    cut.append(Hole(dense(lid, 0.02, True), 0.008, 0.0011))
    c = at(0.420, -0.004)
    e = np.radians(np.linspace(0, 360, 60, endpoint=False))
    oval = np.stack([c[0] + 0.0185 * np.cos(e), c[1] + 0.0058 * np.sin(e)], 1)
    cover = skin.lifted(Lift(lambda uv: 0.0004 + 0 * uv[:, 0]), groove(oval, 0.0007, 0.0012, True), wave(0.0003, 0.12, 9))
    car.add("Cabin_Dash", panel(cover, dense(offset(lid, -0.0009), 0.02, True), (), 0.0011, 0.008, 0.012, mat="C_Skin").shift_uv(0.07, 0.05) + wrapped(text("AIRBAG", 0.0050, "arialbd", mat="C_Skin").tint(1.9), cover, *c), 0.030)
    # The windscreen's air: a long grating before the glass, the sun's sensor in its middle; two small oval ones for the side windows.
    made = []
    line = np.array([(x, foot(x) - 0.030) for x in np.linspace(-0.212, 0.172, 25)])
    v = np.array([skin.find((x, y, O[2] + 0.088)) for x, y in line])
    slot = np.vstack([v + (0, -0.0068), v[::-1] + (0, 0.0068)])
    cut.append(Hole(rounded(ccw(slot), 0.0045, True, 5), 0.012, 0.0010, "C_Dark"))
    n = np.linspace(0, len(v) - 1, 62)[1:-1]
    for k in n:
        q = np.array([np.interp(k, np.arange(len(v)), v[:, i]) for i in (0, 1)])
        if abs(k - (len(v) - 1) / 2) > 0.45:
            made.append(block(0.0011, 0.0132, 0.008, 0.0003, 0.0003, step=0.02, mat="C_Plastic").at(skin.frame(*q, out=-0.0094)))
    made.append(sweep(np.array([skin.at([q], -0.0030)[0] for q in v]), box2(0.0011, 0.0050, 0.0003, 1), up=(0, 0, 1), mat="C_Plastic"))
    mid = skin.frame(*v[len(v) // 2])
    made.append((lathe(bent([(0.0085, -0.004), (0.0085, 0.0012), (0.0066, 0.0024)], 0.0006), 48, mat="C_Plastic") + lathe([(0.0064, 0.0020), (0.0058, 0.0046), (0.0040, 0.0064), (0.0018, 0.0072), (0.0, 0.0074)], 40, mat="C_Gloss")).at(mid))
    for s in (-1, 1):
        q = skin.find((s * 0.600, O[1] + 0.128, O[2] + 0.070))
        oval = lambda k: np.stack([q[0] + (0.0245 * k) * np.cos(e) + 0.004 * s * np.sin(e), q[1] + (0.0150 * k) * np.sin(e)], 1)
        cut.append(Hole(oval(1.0), 0.010, 0.0010, "C_Dark"))
        f = skin.frame(*q)
        # The slats lie along the oval, which leans the other way on the other side, and each ends inside its edge: where the slat's line cuts the oval drawn at 0.92 of its size.
        for k in (-1, 0, 1):
            circle_ = lambda x, y: np.array([(x - 0.004 * s * y / 0.0150) / 0.0245, y / 0.0150])
            go, at = circle_(1.0, 0.150 * s), circle_(0.0, 0.0072 * k)
            t = (-(go @ at) + np.array([-1.0, 1.0]) * math.sqrt((go @ at) ** 2 - (go @ go) * (at @ at - 0.92 ** 2))) / (go @ go)
            made.append(sweep(np.stack([t, 0.0072 * k + 0.150 * s * t, np.full(2, -0.0014)], 1), box2(0.0026, 0.0060, 0.0008, 2), up=(0, 0, 1), mat="C_Plastic").at(f))
    u0, u1 = 0.002, skin.U - 0.002
    car.add("Cabin_Dash", panel(skin, rect(u0, 0.003, u1, skin.V - 0.002, 0.004), cut, 0.0016, 0.010, 0.012, mat="C_Skin") + Geo.join(made), 0.028)
    return skin, rim_


# --- the instruments ---------------------------------------------------------------------------------------------------------------------------------------------------------------
APART, BIG, SMALL = 0.0845, 0.0470, 0.0217
SPEED, REVS, SWAY = swing(0, 280, -129.5, 129.5), swing(0, 7.5, -129.5, 129.5), 45.0
WATER, FUEL = swing(50, 130, -SWAY, SWAY), swing(0, 1, -SWAY, SWAY)
WHITE, RED = "#e9e9e6", "#d5372a"
PLATE = spline(np.array([(0.0, -0.0560), (0.060, -0.0565), (0.100, -0.0580), (0.1235, -0.0555), (0.1400, -0.0440), (0.1490, -0.0260), (0.1525, -0.0050), (0.1490, 0.0160), (0.1375, 0.0360), (0.115, 0.0530), (0.080, 0.0665), (0.040, 0.0750), (0.0, 0.0780), (-0.040, 0.0750),
                         (-0.080, 0.0665), (-0.115, 0.0530), (-0.1375, 0.0360), (-0.1490, 0.0160), (-0.1525, -0.0050), (-0.1490, -0.0260), (-0.1400, -0.0440), (-0.1235, -0.0555), (-0.100, -0.0580), (-0.060, -0.0565)]), 0.004, True)


def ladder(d, x, y, r, w, scale, low, high, step, big, colour=WHITE, line=0.00036, thick=0.0013, long=0.0030, red=None):
    """The scale of these dials: two fine rings with rungs between them, a thick mark at the figures."""
    parts = [(low, high, colour)] if red is None else [(low, red, colour), (red, high, RED)] if red > (low + high) / 2 else [(low, red, RED), (red, high, colour)]
    for a, b, c in parts:
        for q in (r, r - w):
            d.arc(x, y, q, float(scale(a)), float(scale(b)), line, c)
        n = np.arange(low, high + step * 0.01, step)
        d.ticks(x, y, r - w, r, [float(scale(v)) for v in n if a - 1e-6 <= v <= b + 1e-6], line, c)
        d.ticks(x, y, r - w - long, r + 0.0004, [float(scale(v)) for v in np.arange(low, high + big * 0.01, big) if a - 1e-6 <= v <= b + 1e-6], thick, c)
    for v, c in ((low, parts[0][2]), (high, parts[-1][2])):
        d.ticks(x, y, r - w, r, [float(scale(v))], line * 2.2, c)


def small_window():
    """The two small gauges' common window: two arches and a bridge, a round bay for each needle's cap."""
    a = lambda c, r, p, q, n: [(c[0] + r * math.cos(math.radians(t)), c[1] + r * math.sin(math.radians(t))) for t in np.linspace(p, q, n)]
    L, R = (-SMALL, 0.0400), (SMALL, 0.0400)
    p = a(R, 0.0092, 200, 340, 12) + [(0.0345, 0.0385), (0.0415, 0.0395), (0.0425, 0.0500)] + a(R, 0.0268, 32, 126, 14) + [(0.0035, 0.0590), (-0.0035, 0.0590)] + a(L, 0.0268, 54, 148, 14) + [(-0.0425, 0.0500), (-0.0415, 0.0395), (-0.0345, 0.0385)] + a(L, 0.0092, 200, 340, 12) + [(-0.0100, 0.0385), (0.0100, 0.0385)]
    return ccw(rounded(np.array(p), 0.0014, True, 3))


def lcd(name, at, w, h, uv):
    """A part of the game's display picture (clock above on the left, gear, odometer below) as this car's own small display."""
    (u0, v0), (u1, v1) = uv
    quad = Geo([(-w / 2, -h / 2, 0), (w / 2, -h / 2, 0), (w / 2, h / 2, 0), (-w / 2, h / 2, 0)], [(0, 1, 2), (0, 2, 3)], [(u0, v1), (u1, v1), (u1, v0), (u0, v0)], "C_Live").aged(0, 0)
    car._single(f"Live_{name}", at, quad, False, size=1.0)
    car.pictures[name] = "dark"


def instruments():
    w, h, mid = 0.3080, 0.1380, 0.0098                                                  # the picture's size, its middle over the big dials' line
    d = Picture(car, "dials", w, h, 4096, "#37373a", 0.50, 0.010)
    black, dy = "#0d0d0f", -mid
    # Rev counter.
    x, y = -APART, dy
    d.disc(x, y, BIG + 0.0008, black, 0.24)
    ladder(d, x, y, 0.0423, 0.0025, REVS, 0, 7.5, 0.2, 1.0, red=6.6)
    for v in range(1, 8):
        d.figures(x, y, 0.0322, [v], REVS, 0.0050, WHITE, "GOTHICB", by=10, squeeze=0.94)
    d.words("1/min", x - 0.0290, y - 0.0165, 0.0024, WHITE, "GOTHICB").words("x100", x - 0.0290, y - 0.0200, 0.0024, WHITE, "GOTHICB")
    d.words("R32", x + 0.0052, y - 0.0176, 0.0044, "#d9dadb", "arialbi" if os.path.exists("C:/Windows/Fonts/arialbi.ttf") else "arialbd")
    for k, (a, b) in enumerate(((-0.0060, 0.0008), (-0.0044, -0.0006), (-0.0060, -0.0020))):
        d.shape(moved2(rect(-0.0015, -0.0008, 0.0015, 0.0008), x + 0.0002 + a * 1.2, y - 0.0168 + b * 1.25), "#d9dadb")
    # Speedometer.
    x = APART
    d.disc(x, y, BIG + 0.0008, black, 0.24)
    ladder(d, x, y, 0.0423, 0.0025, SPEED, 0, 280, 5, 20)
    for v in range(20, 281, 20):
        d.figures(x, y, 0.0337 if v < 100 else 0.0324, [v], SPEED, 0.0043 if v < 100 else 0.0040, WHITE, "GOTHICB", squeeze=0.92 if v < 100 else 0.80)
    d.words("km/h", x - 0.0008, y - 0.0165, 0.0028, WHITE, "GOTHICB")
    # The small ones.
    d.shape(offset(small_window(), 0.0004) + (0, dy), "#17171a", 0.30)
    for c, scale, lo, hi, step, big, red in ((-SMALL, WATER, 50, 130, 10, 40, 122), (SMALL, FUEL, 0, 1, 0.125, 0.5, 0.125)):
        ladder(d, c, 0.0400 + dy, 0.0193, 0.0020, scale, lo, hi, step, big, line=0.00034, thick=0.0009, long=0.0010, red=red)
    ink = dict(size=0.0033, colour=WHITE, font="GOTHICB", squeeze=0.9)
    d.words("50", -0.0322, 0.0485 + dy, **ink).words("90", -SMALL, 0.0532 + dy, **ink).words("130", -0.0118, 0.0485 + dy, **{**ink, "squeeze": 0.8}).words("\u00b0C", -0.0052, 0.0450 + dy, 0.0024, WHITE, "GOTHICB")
    d.words("0", 0.0128, 0.0500 + dy, **ink).words("1/2", SMALL, 0.0530 + dy, **{**ink, "size": 0.0030}).words("1/1", 0.0315, 0.0482 + dy, **{**ink, "size": 0.0030})
    d.icon("temp", -0.0352, 0.0447 + dy, 0.0050, WHITE, 0.00045).icon("fuel", 0.0088, 0.0447 + dy, 0.0050, WHITE, 0.00045)
    # Arrows and the high beam's sign: dark glass in the plate; the telltales' panel.
    dim = "#4d5050"
    for s in (-1, 1):
        d.shape(np.array([(s * 0.0545, 0.0540 + dy), (s * 0.0500, 0.0592 + dy), (s * 0.0500, 0.0562 + dy), (s * 0.0462, 0.0562 + dy), (s * 0.0462, 0.0518 + dy), (s * 0.0500, 0.0518 + dy), (s * 0.0500, 0.0488 + dy)]), dim, 0.35)
    d.disc(0, 0.0318 + dy, 0.0050, dim, 0.35).icon("beam", 0.0002, 0.0318 + dy, 0.0046, "#2a2b2d", 0.00055)
    d.shape(rect(-0.0220, -0.0415 + dy, 0.0220, 0.0202 + dy, 0.0025), "#0a0a0c", 0.12).shape(rect(-0.0212, -0.0408 + dy, 0.0212, -0.0125 + dy, 0.0016), "#07080b", 0.10)
    d.done(lit=(0.16, 0.42, 1.0))
    dials = {-1: circle(BIG, 120, -APART, dy), 1: circle(BIG, 120, APART, dy)}
    window = small_window() + (0, dy)
    screen = rect(-0.0220, -0.0415 + dy, 0.0220, 0.0202 + dy, 0.0025)
    deep = 0.0040
    M = shifted(D, y=mid)
    face = d.face(PLATE + (0, dy), [offset(dials[-1], 0.0050), offset(dials[1], 0.0050), window, screen]).split(0.014)
    face = face + d.face(offset(window, 0.0004), z=-0.0022) + d.face(offset(screen, 0.0004), z=-0.0016)
    for s in (-1, 1):
        face = face + d.face(circle(BIG + 0.0006, 120, s * APART, dy), z=-deep)
        ring = lathe(bent([(BIG + 0.0068, -0.0004), (BIG + 0.0066, 0.0016), (BIG + 0.0052, 0.0017), (BIG + 0.0044, 0.0008)], [0, 0.0007, 0.0006, 0], 4), 160, mat="C_Ring") + lathe([(BIG + 0.0044, 0.0008), (BIG + 0.0002, -deep)], 160, mat="C_Satin").tint(0.17)
        face = face + ring.move(s * APART, dy, 0)
    lip = lambda o, z, m: strip([np.c_[o, 0 * o[:, 0]], np.c_[o, 0 * o[:, 0] + z]], True, mat=m)
    walls = lip(window, -0.0022, "C_Gloss") + lip(screen, -0.0016, "C_Gloss")
    walls = walls + sweep(np.c_[offset(screen, 0.0009), np.zeros(len(screen))], box2(0.0014, 0.0008, 0.0003, 2), up=(0, 0, 1), closed=True, mat="C_Plastic")
    walls = walls + sweep(np.c_[offset(window, 0.0007), np.zeros(len(window))], box2(0.0011, 0.0007, 0.0002, 2), up=(0, 0, 1), closed=True, mat="C_Plastic")
    for s in (-1, 1):                                                                   # the clock's and the trip's knobs
        stem = pipe(np.array([(s * 0.0400, -0.0425 + dy, -0.002), (s * 0.0442, -0.0450 + dy, 0.0080), (s * 0.0478, -0.0472 + dy, 0.0170)]), 0.0030, 20, mat="C_Plastic")
        cap = lathe(bent([(0.0034, 0.0), (0.0034, 0.0030), (0.0, 0.0034)], 0.0008, 3), 28, mat="C_Plastic").at(frame((s * 0.0478, -0.0472 + dy, 0.0165), (s * 0.35, -0.22, 0.9), (0, 1, 0)))
        walls = walls + stem + cap + lathe([(0.0050, 0.0002), (0.0034, 0.0002)], 32, mat="C_Dark").move(s * 0.0400, -0.0425 + dy)
    car.add("Cabin_Dash", (face + walls).at(M), 0.030)
    # The needles: red, thin, out of domed white caps.
    dome = lambda r, z: lathe([(r, 0.0010), (r, z * 0.50), (r * 0.94, z * 0.72), (r * 0.80, z * 0.88), (r * 0.52, z * 0.975), (0.0, z)], 48, mat="C_Cap")
    big = needle(0.0408, 0.0, 0.0021, 0.0013, 0.0009, 0.0, 0.0, 0.0032) + dome(0.0077, 0.0085)
    tiny = needle(0.0182, 0.0, 0.0014, 0.0010, 0.0007, 0.0, 0.0, 0.0022) + dome(0.0060, 0.0066)
    car.needle("rpm", shifted(D, -APART, 0, -deep), big, table(REVS, 0, 7.5))
    car.needle("speed_kmh", shifted(D, APART, 0, -deep), big, table(SPEED, 0, 280))
    car.needle("water", shifted(D, -SMALL, 0.0400, -0.0022), tiny, table(WATER, 50, 130))
    car.needle("fuel", shifted(D, SMALL, 0.0400, -0.0022), tiny, table(FUEL, 0, 1))
    # The displays: the clock under the revs, the mileage under the speed, the gear in the middle.
    lcd("lcd", shifted(D, -APART, -0.0325, -deep + 0.0002), 0.0310, 0.0120, ((0.030, 0.034), (0.292, 0.250)))
    lcd("lcd2", shifted(D, APART, -0.0325, -deep + 0.0002), 0.0340, 0.0100, ((0.235, 0.725), (0.765, 0.985)))
    car.live("gear", shifted(D, 0, -0.0268, -0.0016 + 0.0002), 0.0235, 0.0235, "white")


def tunnel(rim_):
    """From the hood's lip in to the instruments' plate; the dark gloss of their cover below."""
    c = np.array([0.0, 0.012])
    n = into(D, rim_)
    out = evenly(offset(PLATE, 0.0062), 0.003, True)
    ang = lambda q: np.arctan2(q[:, 1] - c[1], q[:, 0] - c[0])
    order = np.argsort(ang(out))
    a, r = ang(out)[order], np.hypot(*(out - c).T)[order]
    a, r = np.r_[a - 2 * np.pi, a, a + 2 * np.pi], np.r_[r, r, r]
    t = ang(n[:, :2])
    rr = np.interp(t, a, r)
    inner = np.c_[c[0] + rr * np.cos(t), c[1] + rr * np.sin(t), 0 * t + 0.0005]
    world = lambda q: D[:3, 3] + q @ D[:3, :3].T
    a0 = rim_ + (0, 0.0035, 0)
    way = world(inner) - a0
    cage = np.stack([a0, a0 + way * 0.50 + (n[:, 1:2] > 0.04) * np.array([0, 0, 0.004]), a0 + way * 0.93, world(inner)], 1)
    skin = loft(cage, [0, 0.05, 0.004, 0], 0.008, tuple(car.eye), closed=True)
    skin = skin.lifted(wave(0.0003, 0.12, 3, skin.U))
    g = skin.sheet(0.010, "C_Tunnel")
    # The cover's lower part leans to the driver, black and bright.
    xs = np.linspace(-0.140, 0.140, 29)
    low = lambda x: np.interp(abs(x), [0, 0.06, 0.100, 0.1235, 0.140], [-0.0620, -0.0625, -0.0640, -0.0610, -0.0490])
    lip = sweep(np.c_[offset(PLATE, 0.0038), np.full(len(PLATE), 0.0012)], box2(0.0068, 0.0060, 0.0022, 4), up=(0, 0, 1), closed=True, mat="C_Plastic").tint(0.85).at(D)
    sill = loft([[world(np.array([x, low(x), 0.0004])), world(np.array([x, low(x) - 0.010, 0.0200])), world(np.array([x, low(x) - 0.0145, 0.0215])), world(np.array([x, low(x) - 0.0165, 0.010]))] for x in xs], [0, 0.003, 0.003, 0], 0.006, tuple(car.eye))
    car.add("Cabin_Dash", g + lip + sill.sheet(0.010, "C_Gloss"), 0.026)


# --- the steering wheel: three spokes, 368 mm, leather, the airbag's black cover ----------------------------------------------------------------------------------------------------
GAPS = [[(-0.205, 0.785), (0.0, 0.0, 0.812), (0.205, 0.785), (0.0, 0.290)], [(0.0, -0.310), (-0.205, -0.785), (0.0, 0.0, -0.812), (0.205, -0.785)]]                  # inside the V, under the W
SIDE = [[(0.414, 0.690), (0.150, 0.020), (0.280, -0.315), (0.632, 0.515)], [(0.770, 0.190), (0.425, -0.700)]]                                                        # between V and W, the outer crescents


def roundel(r, dome=None, mat="C_Gloss"):
    """The maker's sign, plainly: a disc whose dark gaps leave the V over the W standing (radius r). dome: a height over the radius, for a domed disc."""
    shapes = [np.array([q[-2:] if len(q) == 3 else q for q in g]) for g in GAPS]
    for s in (-1, 1):
        shapes.append(np.array(SIDE[0]) * (s, 1))
        a, b = np.array(SIDE[1])
        t = np.radians(np.linspace(math.degrees(math.atan2(b[1], b[0])), math.degrees(math.atan2(a[1], a[0])), 16))
        shapes.append(np.vstack([[a, b], 0.822 * np.stack([np.cos(t), np.sin(t)], 1)[1:-1]]) * (s, 1))
    shapes.append(rect(-0.152, 0.010, 0.152, 0.030))
    g = Geo.join([sheet2(ccw(np.asarray(q) * r), mat=mat, z=0.0) for q in shapes])
    return g if dome is None else g.split(r * 0.14).map(lambda P: P + np.stack([0 * P[:, 0], 0 * P[:, 0], dome(np.hypot(P[:, 0], P[:, 1]))], 1))


def wheel():
    arms = 3.5
    leather, field = rim(0.1840, 0.0165, 0.0158, [Stub(arms, 0.1390, 0.0470, 0.0175, 0.026, -0.0015), Stub(180 - arms, 0.1390, 0.0470, 0.0175, 0.026, -0.0015), Stub(270, 0.1300, 0.0600, 0.0175, 0.024, -0.0015)],
                         bulges=[(37, 0.0017, 15), (143, 0.0017, 15)], voxel=0.0021, seam=8.0, thread=0.00072, pitch=0.0062, seed=8, band=0.0)
    # Where the leather's pieces meet: beside the lower spoke.
    seams = []
    for ang in (247, 293):
        c, s = math.cos(math.radians(ang)), math.sin(math.radians(ang))
        t = np.radians(np.arange(0, 360, 9))
        q, nrm = field.land(np.stack([(0.1675 + 0.0165 * np.cos(t)) * c, (0.1675 + 0.0165 * np.cos(t)) * s, 0.0158 * np.sin(t)], 1))
        seams.append(pipe(q - nrm * 0.0002, 0.00065, 6, up=nrm, closed=True, mat="C_Dark"))
    # The airbag's cover with its three arms.
    half = [(0.0, 0.0720), (0.030, 0.0695), (0.058, 0.0600), (0.083, 0.0430), (0.106, 0.0320), (0.1365, 0.0285), (0.1395, 0.0040), (0.1365, -0.0190), (0.108, -0.0200), (0.088, -0.0290), (0.074, -0.0500), (0.055, -0.0760), (0.0395, -0.0930), (0.0325, -0.1080),
            (0.0310, -0.1270)]
    rad = [0.09, 0.09, 0.05, 0.05, 0.06, 0.005, 0.05, 0.005, 0.03, 0.03, 0.06, 0.06, 0.03, 0.03, 0.004]
    o = np.array([(x, y) for x, y in half] + [(-x, y) for x, y in half[:0:-1]])
    o = ccw(evenly(rounded(o, rad + rad[:0:-1], True, 6), 0.0034, True))
    hub, ring = np.array([0.0, -0.0030]), circle(0.0540, 150, 0.0, -0.0030)
    far = lambda uv: np.hypot(uv[:, 0] - hub[0], uv[:, 1] - hub[1])
    dome = Lift(lambda uv: 0.0210 * (1 - smooth(far(uv) / 0.150)) + 0.0020 * smooth((0.0555 - far(uv)) / 0.003))
    word = np.stack([0.0200 * np.cos(np.radians(np.arange(0, 360, 6))), -0.1040 + 0.0064 * np.sin(np.radians(np.arange(0, 360, 6)))], 1)
    base = 0.0060
    skin = Plane(shifted(np.eye(4), z=base), [dome, groove(ring, 0.0011, 0.0016, True), groove(word, 0.0006, 0.0011, True), wave(0.0003, 0.07, 6)])
    cover = panel(skin, o, [Hole(circle(0.0352, 120, *hub), 0.0024, 0.0008, floor="C_Dark")], 0.0052, 0.030, 0.0064, arc=6, mat="C_Pad")
    print_ = lambda g, x, y: g.map(lambda q: np.c_[q[:, 0] + x, q[:, 1] + y, q[:, 2] + base + dome.f(np.c_[q[:, 0] + x, q[:, 1] + y]) + skin.lifts[3].f(np.c_[q[:, 0] + x, q[:, 1] + y])])
    marks = print_(text("AIRBAG", 0.0046, "arialbd", mat="C_Pad").tint(0.45), 0, -0.1040)
    top = base + 0.0210
    swell = lambda rr: 0.0022 + 0.0030 * (1 - (np.asarray(rr) / 0.0272) ** 2)
    badge = lathe(bent([(0.0346, -0.001), (0.0346, 0.0040), (0.0290, 0.0044), (0.0284, 0.0014)], [0, 0.0014, 0.0008, 0], 5), 120, mat="C_Satin").tint(1.35) + lathe([(0.0285, 0.0014), (0.0271, 0.0014)], 96, mat="C_Dark")
    n = np.linspace(0.0272, 0.0, 14)
    badge = badge + lathe(np.vstack([[(0.0274, 0.0010)], np.c_[n, swell(n)]]), 96, mat="C_Ring") + roundel(0.0272, lambda rr: swell(rr) + 0.00008)
    # The lower spoke's leather with the R's little plate.
    shield = moved2(rounded([(-0.0165, -0.0072), (0.0145, -0.0072), (0.0175, 0.0072), (-0.0135, 0.0072)], 0.0014, True, 4), 0.0, 0.0)
    tag = plate(shield, 0.0030, 0.0006, mat="C_Ring") + sheet2(offset(shield, -0.0012), mat="C_Gloss", z=0.0001) + text("R", 0.0100, "arialbi" if os.path.exists("C:/Windows/Fonts/arialbi.ttf") else "arialbd", mat="C_Ring", z=0.0002).scale(1.25, 1, 1).move(0.0044, 0)
    tag = tag + Geo.join([sheet2(moved2(rect(-0.0030, -0.0014, 0.0030, 0.0014), x, y), mat="C_Ring", z=0.0002) for x, y in ((-0.0090, 0.0024), (-0.0068, -0.0008), (-0.0095, -0.0040))])
    q, nrm = field.land(np.array([[0.0, -0.1480, 0.0140]]))
    tag = tag.at(frame(q[0] + nrm[0] * 0.0012, nrm[0], (0, 1, 0)))
    collar = lathe(bent([(0.052, -0.085), (0.052, -0.030), (0.046, -0.012)], 0.004), 72, mat="C_Plastic")
    for a in (28, 152):
        leather = leather.worn((0.1675 * math.cos(math.radians(a)), 0.1675 * math.sin(math.radians(a)), 0.012), 0.05, 1.2)
    return leather + Geo.join(seams) + cover + marks + badge.move(hub[0], hub[1], top - 0.0022) + tag + collar


def column():
    """The shroud between the wheel and the instruments, the two flat broad stalks, the lock."""
    o = rounded([(-0.050, -0.064), (0.050, -0.064), (0.062, -0.018), (0.058, 0.030), (0.030, 0.044), (-0.030, 0.044), (-0.058, 0.030), (-0.062, -0.018)], [0.02, 0.02, 0.03, 0.015, 0.03, 0.03, 0.015, 0.03], True, 7)
    body = plate(o, 0.190, 0.0070, (), 0.014, arc=5, mat="C_Plastic").move(0, 0, -0.040)
    g = body + Geo.join([sweep(np.array([(s * 0.0618, -0.012, -0.046), (s * 0.0618, -0.012, -0.225)]), box2(0.0010, 0.0012, 0.0002), up=(1, 0, 0), mat="C_Dark") for s in (-1, 1)])
    for s, signs in ((-1, (("beam", 0.156, 0.0118), ("dip", 0.141, 0.0118), ("right", 0.163, -0.0040))), (1, (("wiper", 0.150, 0.0045), ("washer", 0.163, -0.0095)))):
        n = 15
        t = np.linspace(0, 1, n)
        path = np.stack([s * (0.050 + 0.137 * t), 0.0140 + 0.0155 * t, -0.0780 + 0.004 * t], 1)
        size = np.stack([1 + 0.22 * smooth(t * 1.3), 0.78 + 0.46 * smooth(t * 1.5)], 1)
        arm = sweep(path, box2(0.0145, 0.0270, 0.0052, 5), up=(0, 1, 0), ends="round", round_end=0.004, scale=size, mat="C_Plastic")
        face_ = lambda q: (0.0140 + 0.0155 * (abs(q) - 0.050) / 0.137, -0.0780 + 0.004 * (abs(q) - 0.050) / 0.137 + 0.0145 / 2 * 1.22 + 0.0002)
        g = g + arm + Geo.join([icon(k, 0.0064).move(s * q, face_(q)[0] + dy, face_(q)[1]) for k, q, dy in signs])
        g = g + sweep(np.array([(s * 0.1790, 0.012, -0.0665), (s * 0.1790, 0.045, -0.0665)]), box2(0.0010, 0.0008, 0.0002), up=(0, 0, 1), mat="C_Dark")
    boss = lathe(bent([(0.0205, -0.050), (0.0205, -0.003), (0.0170, 0.0)], 0.003), 48, mat="C_Plastic")
    g = g + (boss + lock(0.0150, ring="C_Ring", key=True).geo).at(shifted(np.eye(4), 0.066, -0.052, -0.076, yaw=20, nod=4))
    car.add("Cabin_Dash", g.at(W), 0.040)


# --- under the roll: knee panel, glovebox, the stack ------------------------------------------------------------------------------------------------------------------------------------
UP = np.array([math.sin(math.radians(4.6)), math.cos(math.radians(4.6))])
down = lambda s_: (-0.018 + s_ * UP[0], -0.050 + s_ * UP[1])                          # (back, up) of the stack's plane at s (minus: under its upper edge)
_low = curve([(-0.72, -0.278), (-0.672, -0.276), (-0.600, -0.268), (-0.450, -0.236), (-0.330, -0.205), (-0.220, -0.200), (-0.110, -0.216)])


def lower():
    """Below the dash's roll: the driver's knee panel, the glovebox with its lid, the skin beside the stack."""
    def front(x, low, r, back):
        zb = float(LOW(x)[0])
        y = face_y(x, zb)
        return [on(x, y + 0.034, zb + 0.004), on(x, y + 0.0125, zb - 0.0020), on(x, y + 0.0125 + back, low), on(x, y + 0.150 + back, low - 0.016)], [0, 0.003, r, 0]
    xs = np.r_[np.linspace(-0.660, -0.500, 17), np.linspace(-0.480, -0.128, 14)]
    made = round_end([front(x, float(_low(x)[0]), 0.034, 0.030 + 0.014 * float(ease(abs(x), 0.45, 0.62))) for x in xs], xs, 0.014, 0)
    knee = loft([m[0] for m in made], np.array([m[1] for m in made]), 0.010, ABOVE, smooth=False).lifted(wave(0.0006, 0.16, 11), wave(0.0002, 0.05, 12))
    car.add("Cabin_Dash", panel(knee, knee.whole(0.001, 0.002), (), 0.0010, 0.004, 0.018, mat="C_Lower"), 0.046)
    xs = np.linspace(0.128, 0.660, 26)
    made = round_end([front(x, -0.262, 0.050, 0.030 + 0.010 * float(ease(x, 0.45, 0.62))) for x in xs], xs, 0.014, 0)
    box = loft([m[0] for m in made], np.array([m[1] for m in made]), 0.010, ABOVE, smooth=False).lifted(wave(0.0006, 0.16, 13), wave(0.0002, 0.05, 14))
    at = lambda x, z: box.find(on(x, face_y(x, float(LOW(x)[0])) + 0.030, z))
    lid = np.array([at(x, z) for x, z in dense(rounded([(0.176, -0.058), (0.644, -0.060), (0.650, -0.150), (0.645, -0.255), (0.262, -0.255), (0.190, -0.150)], [0.008, 0.008, 0.05, 0.03, 0.055, 0.12], True, 8), 0.02, True)])
    lid = ccw(lid)
    car.add("Cabin_Dash", panel(box, box.whole(0.001, 0.002), [Hole(lid, 0.012, 0.0016)], 0.0010, 0.004, 0.018, mat="C_Lower"), 0.046)
    door = box.lifted(Lift(lambda uv: 0.0006 + 0 * uv[:, 0]))
    trap = ccw(np.array([at(x, z) for x, z in rounded([(0.334, -0.080), (0.424, -0.080), (0.414, -0.117), (0.330, -0.117)], 0.0035, True, 4)]))
    grip = ccw(np.array([at(x, z) for x, z in rounded([(0.338, -0.103), (0.411, -0.103), (0.408, -0.1145), (0.336, -0.1145)], 0.0030, True, 4)]))
    c = at(0.386, -0.0915)
    inner = panel(door.lifted(Lift(lambda uv: -0.0016 + 0 * uv[:, 0])), offset(trap, -0.0008), [Hole(grip, 0.011, 0.0016, "C_Dark")], 0.0010, 0.004, 0.012, mat="C_Plastic")
    car.add("Cabin_Dash", panel(door, dense(offset(lid, -0.0013), 0.02, True), [Hole(trap, 0.005, 0.0012, "C_Dark")], 0.0022, 0.012, 0.018, mat="C_Lower").shift_uv(0.09, 0.06) + inner + lock(0.0072, ring="C_Plastic").geo.at(shifted(door.frame(*c), z=-0.0014)), 0.040)
    # Beside the stack.
    for k in (-1, 1):
        ss = np.linspace(0.004, -0.256, 16)
        x0, wide = np.interp(-ss, [0, 0.205, 0.256], [0.1099, 0.0999, 0.0972]), np.interp(-ss, [0, 0.256], [0.043, 0.027])
        cage = [[on(k * a, down(q)[0] + 0.014, down(q)[1]), on(k * a, down(q)[0] - 0.0004, down(q)[1]), on(k * (a + b), down(q)[0] + 0.0050, down(q)[1]), on(k * (a + b + 0.010), down(q)[0] + 0.110, down(q)[1])] for q, a, b in zip(ss, x0, wide)]
        cheek = loft(cage, [0, 0.0030, 0.024, 0], 0.008, (0, -2.0, 0.3)).lifted(wave(0.0005, 0.12, 15 + k))
        car.add("Cabin_Dash", cheek.sheet(0.012, "C_Skin").shift_uv(0.05 * k, 0.03), 0.034)


def nibble(o, centre, r):
    """An outline with a round bite out of it: what lies nearer to the centre than r goes onto the circle."""
    p = dense(np.asarray(o, float), 0.0016, True)
    d = p - centre
    n = np.hypot(*d.T)
    p = np.where((n < r)[:, None], centre + d / np.maximum(n, 1e-6)[:, None] * r, p)
    keep = np.r_[True, np.hypot(*np.diff(p, axis=0).T) > 2e-4]
    return p[keep]


def stack():
    """The brushed frame, the cup holder's lid, the radio, the disc changer, the climate control."""
    grey, F = "C_Alu", shifted(S, z=0.0015)
    g = Geo.join([panel(Plane(F, [wave(0.00008, 0.09, 40 + k)]), ccw(rounded([(k * 0.0932, -0.0010), (k * 0.1090, -0.0010), (k * 0.1076, -0.060), (k * 0.1036, -0.150), (k * 0.0990, -0.2050), (k * 0.0912, -0.2050)], [0.0016, 0.004, 0.05, 0.05, 0.013, 0.0016], True, 5)), (), 0.0013, 0.007, 0.02, mat=grey).shift_uv(0.06 * k, 0.04) for k in (-1, 1)])
    g = g + panel(Plane(F, [wave(0.00008, 0.09, 43)]), rect(-0.0917, -0.0232, 0.0917, -0.0010, 0.0022), (), 0.0011, 0.007, 0.02, mat=grey)
    cup = ribbon(np.array([(-0.0030, 0.0042), (-0.0021, -0.0044), (0.0021, -0.0044), (0.0030, 0.0042)]), 0.0007) + sheet2(np.array([(-0.0023, 0.0), (-0.0018, -0.0040), (0.0018, -0.0040), (0.0023, 0.0)])) + ribbon(np.array([(0.0004, 0.0010), (0.0024, 0.0072)]), 0.0006)
    g = g + cup.tint(0.20).move(0, -0.0100).at(F)
    # The displays: grey-green glass with dark figures; blue at night.
    d = Picture(car, "displays", 0.1200, 0.0300, 2048, "#0a0b0b", 0.16)
    d.shape(rect(-0.0480, 0.0035, 0.0480, 0.0140), "#8c9683").shape(rect(-0.0575, -0.0145, 0.0575, -0.0015), "#8c9683")
    ink = "#1c211d"
    d.words("PLAY", -0.0385, 0.0072, 0.0030, ink, "digital").words("CD2 TR13", 0.0110, 0.0088, 0.0066, ink, "digital").words("TP", -0.0410, 0.0118, 0.0018, "#4b524a", "digital")
    d.words("10 C", -0.0240, -0.0090, 0.0052, ink, "digital").words("21 C", 0.0190, -0.0086, 0.0062, ink, "digital").words("AUTO", 0.0430, -0.0082, 0.0050, ink, "digital")
    for k in range(7):
        d.shape(rect(-0.0535 + 0.0021 * k, -0.0128, -0.0526 + 0.0021 * k, -0.0128 + 0.0014 + 0.0006 * k), ink)
    d.line([(-0.0120, -0.0110), (-0.0100, -0.0085), (-0.0050, -0.0078), (-0.0010, -0.0045), (0.0080, -0.0040)], 0.0004, ink).icon("seat", 0.0035, -0.0085, 0.0062, ink, 0.0006).icon("fan", -0.0510, -0.0040, 0.0030, ink)
    d.done(lit=(0.10, 0.32, 1.0))
    say = lambda words, size=0.0026, font="GOTHICB": text(words, size, font).tint(1.0, 0.98, 0.96)

    def key_(face, o, print_=None, at=None, z=0.0010, dish=0.0003):
        o = ccw(np.asarray(o, float))
        c = (o.min(0) + o.max(0)) / 2 if at is None else np.asarray(at, float)
        cap = panel(Plane(shifted(face, z=z)), o, (), 0.0005, 0.0042, 0.012, arc=3, mat="C_Plastic").shift_uv(c[0] * 7.1, c[1] * 5.3)
        return cap if print_ is None else cap + print_.move(c[0], c[1], z).at(face)
    r_ = lambda x0, y0, x1, y1, r=0.0008: rect(x0 / 1000, y0 / 1000, x1 / 1000, y1 / 1000, r, 3)
    well = lambda o, depth=0.0035: Hole(o, depth, 0.0005, "C_Dark")
    body = lambda face, o, holes: panel(Plane(face, [wave(0.0001, 0.06, 47)]), o, holes, 0.0010, 0.006, 0.014, mat="C_Frame")
    tri = lambda k, x: sheet2(ccw(np.array([(x - 0.0014 * k, 0.0014), (x - 0.0014 * k, -0.0014), (x + 0.0014 * k, 0.0)])), mat="C_Legend", z=0.00006)
    # The radio.
    R = shifted(S, 0, -0.0516, 0.0004)
    lk, rk = np.array([-0.0710, 0.0125]), np.array([0.0705, 0.0110])
    left4 = [("TRE", (-89.5, 13.3, -72.6, 25.2), (-0.0840, 0.0205)), ("BAL", (-69.4, 13.3, -52.0, 25.2), (-0.0572, 0.0205)), ("BAS", (-89.5, -0.2, -72.6, 11.7), (-0.0840, 0.0035)), ("FAD", (-69.4, -0.2, -52.0, 11.7), (-0.0572, 0.0035))]
    right4 = [("FM", (51.0, 11.8, 69.4, 24.0), (0.0555, 0.0195)), ("AM", (71.6, 11.8, 89.5, 24.0), (0.0852, 0.0195)), ("CD", (51.0, -2.0, 69.4, 10.2), (0.0552, 0.0015)), ("CC", (71.6, -2.0, 89.5, 10.2), (0.0855, 0.0015))]
    row = [(-49.4 + 16.62 * k, -27.0, -33.2 + 16.62 * k, -18.2) for k in range(6)]
    keys = [(nibble(r_(*b), lk, 0.0128), say(w, 0.0024), p) for w, b, p in left4] + [(nibble(r_(*b), rk, 0.0116), say(w, 0.0024), p) for w, b, p in right4]
    keys += [(r_(*b), say(str(k + 1), 0.0034), None) for k, b in enumerate(row)] + [(r_(-89.5, -26.6, -77.5, -17.4), say("TIM", 0.0022), None), (r_(-65.0, -26.6, -52.0, -17.4), say("RDS", 0.0022), None)]
    keys += [(r_(51.0 + 13.0 * k, -27.0, 63.4 + 13.0 * k, -17.8), say(w, 0.0022), None) for k, w in enumerate(("AS", "SFL", "SCAN"))]
    keys += [(r_(-82.0, -14.4, -52.0, -2.4), tri(-1, -0.0090) + tri(-1, -0.0062) + tri(1, 0.0062) + tri(1, 0.0090) + ribbon(np.array([(0, -0.0024), (0, 0.0024)]), 0.0006).tint(0.10), None), (r_(51.0, -14.8, 82.0, -3.0), tri(-1, -0.0080) + tri(1, 0.0080) + ribbon(np.array([(0, -0.0024), (0, 0.0024)]), 0.0006).tint(0.10), None)]
    keys += [(r_(-49.4, 8.0, -39.8, 20.6), tri(1, 0).turn(90).move(-0.0018) + tri(1, 0).turn(-90).move(0.0018), None), (r_(-39.0, 8.0, -29.4, 20.6), say("DO", 0.0020), None)]
    tape, glass = r_(-19.5, 6.6, 48.5, 21.0, 0.0016), r_(-49.6, -15.4, 48.6, -1.2, 0.0012)
    g = g + body(R, r_(-91.4, -27.4, 91.4, 27.4, 0.0014), [well(offset(o, 0.0004)) for o, _, _ in keys if area2(o) != 0] + [well(tape, 0.006), well(glass, 0.0022)])
    g = g + Geo.join([key_(R, o, p, at) for o, p, at in keys])
    g = g + panel(Plane(shifted(R, 0, 0, -0.0026, nod=6)), r_(-18.4, 9.0, 47.6, 20.2, 0.0010), (), 0.0006, 0.002, 0.02, mat="C_Gloss") + (say("GAMMA", 0.0026, "arialbi" if os.path.exists("C:/Windows/Fonts/arialbi.ttf") else "arialbd").move(0.0360, 0.0128) + say("DOLBY B NR", 0.0011).move(0.0080, 0.0118) + (sheet2(circle(0.0019, 24), mat="C_Legend") + roundel(0.0019, mat="C_Dark").move(0, 0, 0.00005)).move(-0.0090, 0.0150, 0) + say("VOLKSWAGEN", 0.0017).move(0.0045, 0.0150)).at(shifted(R, 0, 0, -0.0025, nod=6))
    g = g + d.face(rect(-0.0480, 0.0035, 0.0480, 0.0140)).at(shifted(R, -0.0005, -0.0171, -0.0020))
    for c, r, mark in ((lk, 0.0104, True), (rk, 0.0092, False)):
        ring_ = lathe(bent([(r + 0.0019, 0.0002), (r + 0.0017, 0.0020), (r + 0.0004, 0.0020)], 0.0005, 3), 60, mat="C_Satin")
        thing = knob(r, 0.0155, 26, 0.0004, 0.0016, 0.93, mark=None, mat="C_Plastic").geo if mark else lathe(bent([(r, -0.002), (r, 0.0020), (0.0, 0.0016)], 0.0007, 3), 56, mat="C_Plastic") + say("TP", 0.0026).move(0, 0.0010, 0.0018) + say("SET", 0.0015).move(0, -0.0026, 0.0018)
        g = g + (ring_ + thing).at(shifted(R, *c, 0.0004)) + Geo.join([sheet2(moved2(box2(0.0052, 0.0006), k * 0.0157, 0.0), mat="C_Satin", z=0.0011) for k in (-1, 1)]).at(shifted(R, *c))
    # The changer.
    C = shifted(S, 0, -0.1071, 0.0004)
    keys = [(r_(-65.2 + 21.8 * k, -20.4, -44.0 + 21.8 * k, -9.0), say(str(k + 1), 0.0038), None) for k in range(6)] + [(r_(-83.4, -20.6, -68.6, 7.8), say("LOAD", 0.0027), (-0.0760, 0.0040)), (r_(66.6, -21.2, 81.2, 7.2), say("EJECT", 0.0025), (0.0739, 0.0030))]
    slot = np.array([(-0.0660, 0.0072), (-0.0622, 0.0022), (0.0615, 0.0022), (0.0640, 0.0072)])
    g = g + body(C, r_(-91.4, -27.4, 91.4, 27.4, 0.0014), [well(offset(o, 0.0004)) for o, _, _ in keys] + [Hole(rounded(ccw(slot), 0.0010, True, 3), 0.008, 0.0008, "C_Dark")])
    g = g + Geo.join([key_(C, o, p, at) for o, p, at in keys]) + Geo.join([sheet2(circle(0.0011, 16, -0.0546 + 0.0218 * k, -0.0041), mat="C_Legend", z=0.00008).tint(0.55, 0.66, 1.0) for k in range(6)]).at(C)
    g = g + (say("VOLKSWAGEN", 0.0024).move(-0.0655, 0.0200) + (sheet2(circle(0.0025, 28), mat="C_Legend", z=0.00006) + roundel(0.0025, mat="C_Dark").move(0, 0, 0.0001)).move(-0.0808, 0.0198) + say("6 DISC CD CHANGER", 0.0024).move(0.0665, 0.0195)).at(C)
    # The climate control in its brushed frame.
    A = shifted(S, 0, -0.1656, 0.0015)
    opening = r_(-80.6, -20.2, 80.6, 21.6, 0.0055)
    g = g + panel(Plane(A, [wave(0.0001, 0.08, 48)]), r_(-91.6, -30.4, 91.6, 30.0, 0.0022), [Hole(opening, 0.0050, 0.0016)], 0.0013, 0.007, 0.018, mat=grey).shift_uv(0.03, 0.11)
    g = g + panel(Plane(shifted(S, 0, -0.2010, 0.0012)), r_(-88.8, -3.8, 88.8, 3.4, 0.0016), (), 0.0011, 0.006, 0.02, mat=grey).shift_uv(0.08, 0.17)
    H = shifted(S, 0, -0.1656, -0.0012)
    word = [icon("recirc", 0.0048), icon("fan", 0.0044).move(-0.0022) + tri(1, 0).turn(-90).move(0.0036), icon("fan", 0.0044).move(-0.0022) + tri(1, 0).turn(90).move(0.0036), icon("seat", 0.0060).move(0.0020) + icon("right", 0.0030).move(-0.0042, 0.0014), icon("seat", 0.0060).move(0.0020) + icon("right", 0.0030).move(-0.0042, -0.0016),
            sheet2(box2(0.0030, 0.0034), mat="C_Legend", z=0.00006).tint(0.14, 0.55, 1.1), sheet2(box2(0.0030, 0.0034), mat="C_Legend", z=0.00006).tint(1.1, 0.10, 0.08), say("ECON", 0.0024)]
    keys = [(r_(-79.4 + 19.95 * k, -19.0, -60.0 + 19.95 * k, -7.9), w, None) for k, w in enumerate(word)] + [(r_(-79.4, 7.4, -60.2, 20.4), icon("screen", 0.0062), None), (r_(61.0, 7.4, 79.8, 20.4), say("AUTO", 0.0027), None)]
    window = r_(-54.0, 6.4, 60.2, 20.6, 0.0012)
    bars = [Hole(r_(a, -4.6 + 2.35 * k, b, -3.4 + 2.35 * k, 0.0005), 0.003, 0.0003, "C_Dark") for a, b in ((-79.0, -59.6), (61.4, 80.0)) for k in range(5)]
    g = g + body(H, offset(opening, -0.0006), [well(offset(o, 0.0004)) for o, _, _ in keys] + [well(window, 0.0020)] + bars) + Geo.join([key_(H, o, p, at) for o, p, at in keys])
    g = g + d.face(rect(-0.0560, -0.0145, 0.0560, -0.0015)).at(shifted(H, 0.0031, 0.0215, -0.0018)) + (say("CLIMAtronic", 0.0029).move(-0.0325, 0.0008) + (sheet2(circle(0.0026, 28), mat="C_Legend", z=0.00006) + roundel(0.0026, mat="C_Dark").move(0, 0, 0.0001)).move(-0.0500, 0.0008)).at(H)
    car.add("Cabin_Console", g, 0.030)


# --- the console: a brushed lid, the lever in its frame, the handbrake --------------------------------------------------------------------------------------------------------------------------
def leather_gaiter(foot, neck_r, neck, seed=3):
    """The lever's gaiter: thin leather that hangs from the collar in loose uneven folds and lies in its frame; a sewn edge runs down on the driver's side. foot: the outline in the frame, neck: the
    collar's place (x, y, z)."""
    rng = np.random.default_rng(seed)
    n, m = 144, 40
    o = evenly(foot, lengths(foot, True)[-1] / n, True)
    o = o[np.argsort(np.arctan2(o[:, 1], o[:, 0]))]
    a = np.arctan2(o[:, 1], o[:, 0])
    r0 = np.hypot(*o.T)
    waves = [(rng.integers(2, 6), rng.uniform(0, 6.28), rng.uniform(3.0, 9.0), rng.uniform(0, 6.28), rng.uniform(0.5, 1.0)) for _ in range(9)]
    rows = []
    for j in range(m + 1):
        t = j / m
        rise = t ** 1.55                                                            # flat by the frame, steep by the collar
        c = np.array(neck[:2]) * (0.25 * t + 0.75 * t ** 2.2)
        r = r0 + (neck_r - r0) * (1 - (1 - t) ** 1.55)
        fold = sum(k * np.sin(p * a + q + s_ * 2.2 * t) * np.sin(s_ * 3.1 * t + q2 + 0.9 * np.sin(a + q)) for p, q, s_, q2, k in waves) / 5.0
        slack = np.sin(np.pi * np.clip(t, 0, 1)) ** 0.8
        ring_ = 0.55 * np.sin(2 * np.pi * (2.3 * t + 0.10 * np.sin(2 * a + 1.0) + 0.08 * np.sin(3 * a)))
        r = r + slack * (0.0052 * fold + 0.0040 * ring_)
        z = neck[2] * rise + slack * 0.0034 * fold
        rows.append(np.stack([c[0] + r * np.cos(a), c[1] + r * np.sin(a), np.maximum(z, -0.001) + 0 * a], 1))
    g = np.array(rows).transpose(1, 0, 2)
    g = np.concatenate([g, g[:1]], 0)
    skin = Surface(g)
    if skin.normal([[skin.U * 0.3, skin.V * 0.3]])[0][2] < 0:
        skin = Surface(g[::-1])
    k = int(np.argmin(np.abs(np.arctan2(g[:, 0, 0], -g[:, 0, 1]))))
    u = skin.U * (k / (len(g) - 1) if np.allclose(skin.at([[0, 0]])[0], g[0, 0], atol=0.004) else 1 - k / (len(g) - 1))
    line = np.array([(u, v) for v in np.linspace(0.006, skin.V - 0.004, 40)])
    skin = skin.lifted(groove(line, 0.0011, 0.0016))
    return skin.sheet(0.0045, "C_Hide") + stitches(skin, line, 0.0058, 0.0042, 0.0006, double=0.0075, seed=5).tint(1.8)


def console():
    #        back,    outer, inner,  rail,   valley
    line = [(0.035, 0.1200, 0.0920, -0.232, -0.300), (-0.010, 0.1165, 0.0890, -0.243, -0.304), (-0.045, 0.1120, 0.0845, -0.260, -0.312), (-0.085, 0.1060, 0.0790, -0.283, -0.322), (-0.125, 0.1010, 0.0750, -0.301, -0.328), (-0.200, 0.0950, 0.0705, -0.322, -0.338),
            (-0.265, 0.0925, 0.0685, -0.333, -0.346), (-0.330, 0.0910, 0.0670, -0.338, -0.352), (-0.450, 0.0890, 0.0650, -0.340, -0.356), (-0.700, 0.0860, 0.0630, -0.334, -0.352)]
    cage = []
    for y, a, b, r, v in line:
        half = [(a + 0.012, -0.470), (a + 0.006, r - 0.052), (a, r - 0.040), (a - 0.0015, r - 0.002), (b, r - 0.001), (b - 0.004, v)]
        cage.append([on(-p, y, q) for p, q in half] + [on(p, y, q) for p, q in half[::-1]])
    skin = loft(cage, [0, 0.006, 0.006, 0.009, 0.0050, 0.006, 0.006, 0.0050, 0.009, 0.006, 0.006, 0], 0.010, ABOVE).lifted(wave(0.0005, 0.12, 25))
    car.add("Cabin_Console", panel(skin, skin.whole(0.001, 0.002), (), 0.0008, 0.004, 0.018, mat="C_Lower"), 0.046)
    # The brushed lid under the stack's foot, its lower lip.
    a, b = on(0, -0.006, -0.2895), on(0, -0.0820, -0.3135)
    L = frame((a + b) / 2, np.cross((1, 0, 0), a - b), a - b)
    h = np.linalg.norm(a - b) / 2
    lid = panel(Plane(L, [Lift(lambda uv: 0.0022 * np.exp(-((uv[:, 1] + h - 0.0065) / 0.0042) ** 2) - 0.0012 * (uv[:, 0] / 0.07) ** 2, lines=[(np.array([(-0.1, -h + 0.0065 + e), (0.1, -h + 0.0065 + e)]), False, [0.0]) for e in (-0.006, -0.003, 0, 0.003, 0.006)]), wave(0.0002, 0.08, 26)]),
                ccw(rounded([(-0.0735, -h), (0.0735, -h), (0.0835, h), (-0.0835, h)], 0.004, True, 5)), (), 0.0022, 0.010, 0.010, mat="C_Alu")
    # The satin frame round the lever's leather.
    a, b = on(0, -0.0930, -0.3165), on(0, -0.2560, -0.3420)
    T = frame((a + b) / 2, np.cross((1, 0, 0), a - b), a - b)
    h = np.linalg.norm(a - b) / 2
    outer = ccw(rounded([(-0.0550, -h), (0.0550, -h), (0.0690, -h + 0.052), (0.0735, h), (-0.0735, h), (-0.0690, -h + 0.052)], [0.022, 0.022, 0.05, 0.010, 0.010, 0.05], True, 7))
    inner = ccw(rounded([(-0.0400, -h + 0.0230), (0.0400, -h + 0.0230), (0.0600, -h + 0.062), (0.0655, h - 0.0065), (-0.0655, h - 0.0065), (-0.0600, -h + 0.062)], [0.020, 0.020, 0.05, 0.014, 0.014, 0.05], True, 7))
    ring_ = panel(Plane(shifted(T, z=0.0032), [wave(0.0002, 0.07, 27)]), outer, [Hole(inner, 0.016, 0.0022, floor="C_Dark")], 0.0022, 0.008, 0.012, mat="C_Satin")
    car.add("Cabin_Console", lid + ring_, 0.024)
    # The lever: its gaiter of thin leather with a sewn edge towards the driver, the collar, the knob with the pattern on top.
    into_ = lambda q: into(T, np.atleast_2d(on(*q)))[0]
    knob_top, foot_ = into_((0.0, -0.1990, -0.1950)), into_((0.0, -0.1560, -0.3150))
    axis = unit(knob_top - foot_)
    neck = foot_ + axis * 0.0640
    gaiter = leather_gaiter(offset(inner, -0.0012), 0.0150, neck + axis * 0.004).move(0, 0, -0.003)
    K = frame(knob_top, axis, (0, 1, 0))
    prof = [(0.0150, -0.0720), (0.0152, -0.0665), (0.0150, -0.0600), (0.0162, -0.0520), (0.0200, -0.0380), (0.0225, -0.0240), (0.0226, -0.0140), (0.0214, -0.0070)]
    knob_ = lathe(spline(np.array(prof), 0.002), 72, mat="C_Hide") + lathe(bent([(0.0158, -0.0735), (0.0168, -0.0720), (0.0168, -0.0610), (0.0156, -0.0595)], 0.0010, 4), 72, mat="C_Satin")
    cap = lathe(bent([(0.0213, -0.0085), (0.0212, -0.0040), (0.0172, 0.0008), (0.0150, 0.0006)], [0, 0.0022, 0.0022, 0], 5), 96, mat="C_Ring") + lathe([(0.0151, 0.0006), (0.0090, 0.0011), (0.0, 0.0013)], 64, mat="C_Gloss")
    grid_ = [np.array([(x * 0.0052, 0.0046), (x * 0.0052, -0.0046)]) for x in (-1, 0, 1)] + [np.array([(-0.0052, 0.0), (0.0052, 0.0)])]
    pattern = Geo.join([ribbon(q, 0.0007) for q in grid_] + [text(str(n), 0.0030, "GOTHICB").move(x * 0.0052, y) for n, x, y in ((1, -1, 0.0072), (3, 0, 0.0072), (5, 1, 0.0072), (2, -1, -0.0072), (4, 0, -0.0072), (6, 1, -0.0072))]).move(0, 0, 0.0014)
    car.add("Cabin_Console", gaiter.at(T) + (knob_ + cap + pattern).at(T @ K), 0.030)
    # The handbrake: a slim leather grip with a satin button.
    base, tip = on(0.012, -0.590, -0.330), on(0.012, -0.335, -0.262)
    w = unit(tip - base)
    arm = sweep(np.array([base, base + w * 0.075, base + w * 0.10]), box2(0.020, 0.026, 0.005), up=(0, 0, 1), mat="C_Plastic")
    size = np.array([1.05, 1.08, 1.02, 0.98, 0.96, 0.96, 0.97, 0.98, 0.98, 0.97, 0.95, 0.92])
    hold = sweep(np.array([base + w * t for t in np.linspace(0.080, 0.250, 12)]), box2(0.0260, 0.0300, 0.0105, 6), up=(0, 0, 1), ends="round", round_end=0.003, scale=size, mat="C_Hide")
    push = lathe(bent([(0.0088, -0.004), (0.0088, 0.0100), (0.0, 0.0115)], 0.0025), 32, mat="C_Satin").at(frame(base + w * 0.252, w, (0, 0, 1)))
    slot_ = sheet2(rounded([(-0.017, -0.150), (0.017, -0.150), (0.017, 0.130), (-0.017, 0.130)], 0.015), mat="C_Dark").at(frame(on(0.012, -0.500, -0.3535), (0, 0, 1), (0, 1, 0)))
    car.add("Cabin_Console", arm + hold + push + slot_, 0.030)


# --- the mirror ------------------------------------------------------------------------------------------------------------------------------------------------------------------------
def rear_mirror():
    at = np.array([0.0, 0.205, 0.5080])
    M = frame(at, unit(car.eye - at) + unit((0, -1, 0.02)))
    base = np.array([0.0, 0.256, 0])
    base[2] = car.shell.glass_over(base[0], base[1]) - 0.0005
    slope = np.array(car.shell.ray((base[0], base[1] + 0.03, 0.0), (0, 0, 1), "glass", True)[1]) - base
    down_ = unit(np.cross(unit(slope), (1, 0, 0)))
    down_ = down_ if down_[2] < 0 else -down_
    q = into(M, base + down_ * 0.016)
    o = ccw(rounded([(-0.112, -0.030), (0.112, -0.030), (0.118, 0.004), (0.104, 0.034), (-0.104, 0.034), (-0.118, 0.004)], [0.016, 0.016, 0.05, 0.020, 0.020, 0.05], True, 8))
    body, glass = mirror(o, 0.034, 0.0050, 0.0018, [(0.0, 0.010, -0.026), tuple(0.5 * np.array([0.0, 0.010, -0.036]) + 0.5 * q), tuple(q)], 0.0075, 0.0115, mat="C_Plastic")
    wedge = taper(box2(0.040, 0.046, 0.010, 5), box2(0.022, 0.026, 0.008, 5), 0.019, 0.004, mat="C_Plastic").at(frame(base, down_, -unit(slope)))
    lever = plate(rounded([(-0.0075, -0.010), (0.0075, -0.010), (0.0060, 0.010), (-0.0060, 0.010)], 0.004), 0.0055, 0.0016, mat="C_Plastic").at(shifted(M, 0.0, -0.0360, -0.010, nod=8))
    car.add("Cabin_Mirror", body.at(M) + wedge + lever, 0.01)
    car.glass(shifted(M, z=0.0002), glass)


# --- pillars, door tops: what frames the view ---------------------------------------------------------------------------------------------------------------------------------------------
# The windscreen's and the door glass's edge of the left pillar, from the dash up (the lowest points lie under the dash and the door's top).
SCREEN = np.array([(-0.690, 0.548, 0.271), (-0.672, 0.493, 0.311), (-0.651, 0.428, 0.359), (-0.621, 0.335, 0.427), (-0.597, 0.261, 0.477), (-0.581, 0.200, 0.517), (-0.563, 0.149, 0.549), (-0.551, 0.105, 0.574), (-0.536, 0.068, 0.595), (-0.527, 0.036, 0.613), (-0.510, 0.014, 0.629)])
DOOR = np.array([(-0.768, 0.425, 0.232), (-0.746, 0.370, 0.283), (-0.720, 0.311, 0.333), (-0.691, 0.241, 0.390), (-0.665, 0.180, 0.442), (-0.643, 0.117, 0.484), (-0.625, 0.066, 0.517), (-0.611, 0.021, 0.543), (-0.598, -0.013, 0.565), (-0.586, -0.043, 0.584), (-0.578, -0.085, 0.599)])


def fair(p, n=26):
    """The measured points (good to a few millimetres) as a smooth curve: a cubic along its own length."""
    t = lengths(p) / lengths(p)[-1]
    k = np.polyfit(t, p, 3)
    u = np.linspace(0, 1, n)[:, None]
    return ((k[0] * u + k[1]) * u + k[2]) * u + k[3]


def pillar(s):
    a, b = fair(SCREEN) * (-s, 1, 1), fair(DOOR) * (-s, 1, 1)
    way = unit(np.gradient(a, axis=0))
    n = unit(np.cross(way, unit(b - a)))
    n = n * np.sign((n * (np.array([0, -0.3, 0.4]) - a)).sum(1))[:, None]
    e = b - a
    # All of it goes on down behind the dash's end: the wing's paint stood in the corner.
    foot_ = np.array([-s * 0.010, 0.030, -0.055]) * np.array([[1.0], [0.5]])
    top_ = np.array([[0.5], [1.0]])                                                     # and on up behind the headlining's corner
    a, b = np.vstack([a[0] + foot_, a, a[-1] + top_ * (-s * 0.014, -0.022, 0.013)]), np.vstack([b[0] + foot_, b, b[-1] + top_ * (-s * 0.010, -0.034, 0.013)])
    n, e = np.vstack([n[:1], n[:1], n, n[-1:], n[-1:]]), np.vstack([e[:1], e[:1], e, e[-1:], e[-1:]])
    # The cloth goes on along the glass over most of the border printed on it (car_bands.py: 11 mm from the paint's edge, which stands 6 mm further in than these points), so that the driver sees cloth right
    # up to the view and not a black band; from outside the print hides it. The glass turns away from the pillar's own slope there, so its height is looked up.
    rim, t = a - (s * 0.015, 0, 0), np.linspace(-1, 1, len(a))
    height = np.array([car.shell.glass_over(x, y) or np.nan for x, y, _ in rim])
    know = ~np.isnan(height) & (np.abs(height - a[:, 2]) < 0.020)
    rim[:, 2] = np.polyval(np.polyfit(t[know], height[know] - a[know, 2], 3), t.clip(t[know].min(), t[know].max())) + a[:, 2] - 0.0056
    log(f"  pillar: the glass over its edge known at {know.sum()} of {len(a)} places")
    cage = within(np.stack([rim, a + n * 0.0140 + e * 0.05, a + n * 0.0185 + e * 0.52, a + n * 0.0040 + e * 0.70], 1), s, what="paint")
    skin = loft(cage, [0, 0.009, 0.014, 0], 0.008, (0, -0.4, 0.35)).lifted(wave(0.0001, 0.16, 9))
    car.add("Cabin_Roof", panel(skin, skin.whole(0.001, 0.002), (), 0.0008, 0.004, 0.010, mat="C_Post"), 0.030)
    rubber = bulb(within(b + n * 0.004 - e * 0.245, s, 0.012, "paint"), n, 0.0072, 0.003)
    cover = loft(within(np.stack([b + n * 0.000 - e * 0.36, b + n * 0.0060 - e * 0.20, b + n * 0.0065 + e * 0.015, b - n * 0.004 + e * 0.035], 1), s, what="paint"), [0, 0.003, 0.003, 0], 0.008, (0, -0.4, 0.35))
    cover = cover.sheet(0.012, "C_Rubber")
    i = ((cover.P[:, None] - b[None]) ** 2).sum(2).argmin(1)                            # its outer edge lies in the door's shut line: dark, seen from outside
    cover = cover.tint(np.where(((cover.P - b[i]) * e[i]).sum(1) > 0.020 * (e[i] ** 2).sum(1), 0.12, 1.0))      # the edge alone (the face the driver sees ends at 0.015: at 0.004 it had black tongues)
    car.add("Cabin_Roof", rubber + cover, 0.030)


def top_of(y):
    return 0.252 - 0.0333 * y + 0.010 * float(ease(y, 0.12, 0.32))


def door_frame(point, s, tilt=0.0):
    """A face on the door: x to the front on the left door, to the back on the right one."""
    return frame(point, (-s * math.cos(math.radians(tilt)), 0, math.sin(math.radians(tilt))), (0, 0, 1))


def door(s):
    node, k = "Cabin_Door_L" if s < 0 else "Cabin_Door_R", -s
    ys = np.r_[np.linspace(0.430, 0.0, 14), np.linspace(-0.040, -0.655, 16)]
    cage = [[(s * 0.7560, y, top_of(y) - 0.012), (s * 0.7510, y, top_of(y) + 0.001), (s * 0.7080, y, top_of(y) - 0.003), (s * 0.6970, y, top_of(y) - 0.0935), (s * 0.7090, y, top_of(y) - 0.0990)] for y in ys]
    k_ = ease(ys, 0.24, 0.31)[:, None, None]                                            # by the mirror the body is narrower
    cage = np.array(cage) * (1 - k_) + within(cage, s) * k_
    skin = loft(cage, [0, 0.005, 0.026, 0.005, 0], 0.010, ABOVE).lifted(wave(0.0006, 0.15, 12), wave(0.0002, 0.05, 13))
    # The inner handle: a round-ended frame, the pocket, the satin lever; the mirror's knob (the window's switch on the other side).
    c = np.array([s * 0.7010, 0.052, top_of(0.052) - 0.0480])
    F = door_frame(c, s, 7.0)
    a = np.radians(np.linspace(-90, 90, 17))
    shape = lambda grow: ccw(np.vstack([rounded([(0.030, 0.0262 + grow), (-0.0590 - grow, 0.0262 + grow), (-0.0590 - grow, -0.0262 - grow), (0.030, -0.0262 - grow)], [0, 0.007 + grow, 0.007 + grow, 0], False, 6)[1:-1], np.stack([0.0320 + (0.0262 + grow) * np.cos(a), (0.0262 + grow) * np.sin(a)], 1)]) * (k, 1))
    hole = ccw(np.array([skin.find(q) for q in F[:3, 3] + shape(0.0006)[:, :1] * F[:3, 0] + shape(0.0006)[:, 1:] * F[:3, 1]]))
    lip = sweep(np.array([(s * 0.7535, y, top_of(y) + 0.0045) for y in np.linspace(0.250, -0.645, 26)]), box2(0.0055, 0.0120, 0.0024, 4), up=(0, 0, 1), mat="C_Rubber")
    pin = np.array([s * 0.7360, -0.560, top_of(-0.560) - 0.0005])
    pin_ = lathe(bent([(0.0072, 0.0), (0.0068, 0.0018), (0.0042, 0.0022), (0.0042, 0.0185), (0.0, 0.0200)], [0, 0.001, 0.001, 0.0022, 0], 4), 32, mat="C_Plastic").at(frame(pin, (0, 0, 1), (0, 1, 0)))
    car.add(node, panel(skin, skin.whole(0.001, 0.002), [Hole(hole, 0.010, 0.0010)], 0.0008, 0.004, 0.014, mat="C_Skin") + lip + pin_, 0.036)
    pocket = rounded([(k * -0.0520, -0.0190), (k * 0.0085, -0.0190), (k * 0.0085, 0.0190), (k * -0.0520, 0.0190)], 0.0050, True, 5)
    holes = [Hole(ccw(pocket), 0.024, 0.0014, "C_Plastic", "C_Plastic"), Hole(circle(0.0125, 48, k * 0.0330, 0.0), 0.004, 0.0008, "C_Dark") if s < 0 else Hole(moved2(box2(0.0155, 0.0290, 0.0022), k * 0.0300, 0.0), 0.004, 0.0008, "C_Dark")]
    g = panel(Plane(shifted(F, z=0.0026)), shape(0.0), holes, 0.0024, 0.010, 0.010, mat="C_Plastic")
    flap = ccw(rounded(np.array([(-0.0512, -0.0182), (0.0060, -0.0182), (0.0066, -0.0100), (-0.0170, -0.0085), (-0.0270, 0.0000), (-0.0330, 0.0165), (-0.0512, 0.0176)]) * (k, 1), [0.003, 0.003, 0.003, 0.012, 0.014, 0.004, 0.003], True, 5))
    swell = Lift(lambda uv: 0.0040 * np.clip((-k * uv[:, 0] + 0.010) / 0.050, 0, 1) - 0.0020 * ((uv[:, 1] + 0.004) / 0.02) ** 2)
    g = g + panel(Plane(shifted(F, z=-0.0055), [swell]), flap, (), 0.0018, 0.007, 0.006, mat="C_Satin")
    if s < 0:
        g = g + (lathe(bent([(0.0118, -0.004), (0.0116, 0.0012), (0.0092, 0.0022)], 0.0006, 3), 48, mat="C_Plastic") + knob(0.0088, 0.0085, 24, 0.0004, 0.0012, 0.95, mark="dot", mat="C_Plastic").geo).at(shifted(F, k * 0.0330, 0, 0.0026))
    else:
        g = g + rocker(0.0130, 0.0250, 5.0, 0.0030, legend=icon("up", 0.0040)).geo.at(shifted(F, k * 0.0300, 0, 0.0022))
    car.add(node, g, 0.022)
    # The card: a band, the hollow, the armrest, the lower part.
    end = (0.150, 0.300) if s < 0 else (-0.080, 0.030)
    arm = lambda y: 0.650 + 0.053 * float(ease(y, *end))
    cage = []
    for y in ys:
        t, a_ = top_of(y), arm(y)
        cage.append([(s * q, y, t - h) for q, h in ((0.7150, 0.0920), (0.7030, 0.1005), (0.7000, 0.1290), (0.7120, 0.1360), (0.7150, 0.1650), (a_, 0.1800), (a_ + 0.005, 0.2600), (0.7080, 0.2860), (0.7090, 0.5300), (0.7300, 0.5450))])
    card = loft(cage, [0, 0.004, 0.006, 0.006, 0.016, 0.020, 0.028, 0.016, 0.012, 0], 0.010, ABOVE).lifted(wave(0.0007, 0.15, 31), wave(0.0002, 0.05, 32))
    at = lambda y, x, h: card.find((s * x, y, top_of(y) - h))
    y_ = np.linspace(end[0] - 0.02, -0.640, 40)
    seam = np.array([at(y, arm(y) + 0.030, 0.1735) for y in y_])
    border = lambda y0, h0, h1, q0, q1: None
    v_split = np.array([at(y, 0.7080, 0.2830) for y in np.linspace(0.425, -0.650, 40)])
    top_v, low_v = card.V - 0.002 if v_split[:, 1].mean() < card.V / 2 else 0.002, 0.002 if v_split[:, 1].mean() < card.V / 2 else card.V - 0.002
    side = 1 if top_v > low_v else -1
    upper = np.vstack([v_split + (0, 0.0005 * side), np.array([(q[0], top_v) for q in v_split[::-1]])])
    under = np.vstack([v_split - (0, 0.0005 * side), np.array([(q[0], low_v) for q in v_split[::-1]])])
    soft = card.lifted(groove(seam, 0.0011, 0.0018))
    car.add(node, panel(soft, ccw(upper), (), 0.0010, 0.004, 0.014, mat="C_Hide") + stitches(soft, seam + (0, 0.0032), 0.0066, 0.0046, 0.0006, seed=33), 0.036)
    mouth = card.find((s * 0.7085, 0.232, top_of(0.232) - 0.3650))
    cone = grille(circle(0.056, 48, *mouth), 0.0019, 0.0084)
    car.add(node, panel(card, ccw(under), cone, 0.0010, 0.004, 0.018, mat="C_Lower").shift_uv(0.04 * s, 0.02) + lathe(bent([(0.0660, -0.001), (0.0640, 0.0040), (0.0600, 0.0040), (0.0590, 0.0004)], 0.0016, 4), 72, mat="C_Plastic").at(card.frame(*mouth)), 0.044)
    # The map pocket's wall in front of the lower part.
    if True:
        line = [(0.130, 0.300), (0.090, 0.330), (0.020, 0.345), (-0.200, 0.350), (-0.420, 0.352), (-0.560, 0.340), (-0.600, 0.310)]
        q = np.array([(y, top_of(y) - h) for y, h in evenly(spline(np.array(line), 0.01), 0.02)])
        wide = 0.034 * np.sin(np.linspace(0, np.pi, len(q))) ** 0.35
        cage = [[(s * 0.7080, y, z + 0.004), (s * (0.7070 - w_), y, z), (s * (0.7040 - w_), y, z - 0.120), (s * 0.7090, y, z - 0.165)] for (y, z), w_ in zip(q, wide)]
        bag = loft(cage, [0, 0.004, 0.030, 0], 0.010, ABOVE).lifted(wave(0.0006, 0.12, 34))
        car.add(node, bag.sheet(0.016, "C_Lower"), 0.050)
    if s < 0:                                                                         # the satin plate with the pull and the windows' switches
        y0, y1 = -0.100, 0.172
        m = (y0 + y1) / 2
        T = frame((s * 0.6790, m, top_of(m) - 0.1655), (-s * 0.20, 0, 1.0), (s, 0, 0.2))
        x = lambda y: (y - m) * (1 if np.dot(T[:3, 0], (0, 1, 0)) > 0 else -1)
        o = ccw(rounded([(x(y0), -0.0270), (x(y1), -0.0270), (x(y1), 0.0240), (x(y0 + 0.008), 0.0240)], [0.0060, 0.0060, 0.0060, 0.0100], True, 6))
        pull = ccw(rounded([(x(-0.082), -0.0110), (x(0.018), -0.0110), (x(0.014), 0.0125), (x(-0.076), 0.0125)], [0.0060, 0.0080, 0.0080, 0.0080], True, 6))
        block_ = ccw(rounded([(x(0.044), -0.0150), (x(0.118), -0.0150), (x(0.118), 0.0140), (x(0.044), 0.0140)], 0.0030, True, 4))
        g = panel(Plane(shifted(T, z=0.0050), [wave(0.0002, 0.07, 36)]), o, [Hole(pull, 0.034, 0.0030, "C_Dark", "C_Plastic"), Hole(block_, 0.003, 0.0010, "C_Plastic", "C_Plastic")], 0.0042, 0.018, 0.012, arc=6, mat="C_Satin")
        for y in (0.063, 0.099):
            g = g + rocker(0.0300, 0.0215, 7.0, 0.0042, legend=icon("up", 0.0040).turn(-90)).geo.at(shifted(T, x(y), 0.0, 0.0024))
        car.add(node, g, 0.022)
        cup_ = loft([[(s * 0.6800, y, top_of(y) - 0.186), (s * (0.6500 - w_), y, top_of(y) - 0.190), (s * (0.6560 - w_), y, top_of(y) - 0.190 - 0.034 * h_), (s * 0.6700, y, top_of(y) - 0.192 - 0.040 * h_)] for y, w_, h_ in ((0.030, -0.004, 0.15), (0.018, 0.003, 0.75), (-0.030, 0.005, 1.0), (-0.078, 0.003, 0.75), (-0.090, -0.004, 0.15))], [0, 0.003, 0.012, 0], 0.008, ABOVE)
        car.add(node, cup_.sheet(0.010, "C_Plastic"), 0.030)
    else:                                                                             # the slanting grab handle: black, with a satin face
        p = np.array([(s * 0.700, -0.030, top_of(-0.030) - 0.250), (s * 0.655, -0.018, top_of(-0.018) - 0.236), (s * 0.640, 0.010, top_of(0.010) - 0.205), (s * 0.644, 0.052, top_of(0.052) - 0.158), (s * 0.658, 0.088, top_of(0.088) - 0.120), (s * 0.706, 0.100, top_of(0.100) - 0.112)])
        path = rounded(p, [0, 0.020, 0.05, 0.05, 0.020, 0], False, 6)
        grip = sweep(evenly(path, 0.008), box2(0.0300, 0.0260, 0.0090, 5), up=(-s, 0, 0), ends="round", round_end=0.004, mat="C_Plastic")
        face_ = evenly(np.array([p[2] + (-s * 0.0134, -0.006, -0.007), p[3] + (-s * 0.0134, 0, 0), p[4] + (-s * 0.0120, -0.004, -0.004)]), 0.008)
        car.add(node, grip + sweep(face_, box2(0.0220, 0.0040, 0.0018, 4), up=(-s, 0, 0), ends="round", round_end=0.0018, mat="C_Satin"), 0.026)
    # The black corner before the glass.
    c = np.array([(s * 0.7480, 0.2540, top_of(0.254) - 0.002), (s * 0.7420, 0.400, top_of(0.400) - 0.004), (s * 0.6860, 0.2440, 0.3920)])
    f = frame(c.mean(0), np.cross(c[1] - c[0], c[2] - c[0]) * (1 if np.cross(c[1] - c[0], c[2] - c[0])[0] * s < 0 else -1), (0, 0, 1))
    o = into(f, c)[:, :2]
    car.add(node, panel(Plane(shifted(f, z=0.004), [wave(0.0003, 0.08, 14)]), rounded(ccw(o), 0.008), (), 0.0030, 0.012, 0.010, mat="C_Plastic"), 0.024)
    # The rear edge of the outside mirror's foot, seen through the window beside that corner: in the sun the old model's plastic stood there like a loose light stick. The same faces once more,
    # just over them, in a black without sheen.
    t = car.shell.tri[[car.shell.names[i].startswith("WingMirror.022_PlasticBlack") for i in car.shell.node]]
    m, n = t.mean(1), np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    t = t[(np.abs(m[:, 0] - s * 0.714) < 0.055) & (np.abs(m[:, 1] - 0.2295) < 0.005) & (n[:, 1] < -0.5 * np.linalg.norm(n, axis=1))]
    log(f"{node}: {len(t)} faces of the mirror's foot in black")
    # They go with the neck they lie on (cars_join.py, NEARER; the file's axes: x right, y up, z back).
    share, (nearer, back) = np.clip((np.abs(t[:, :, 0]) - NEARER["turbohatch"]["start"]) / (NEARER["turbohatch"]["end"] - NEARER["turbohatch"]["start"]), 0, 1), NEARER["turbohatch"]["step"]
    t = t + share[:, :, None] * np.array([-s * nearer, -back, 0.0])
    car.add(node, Geo(t.reshape(-1, 3) - (0, 0.0007, 0), np.arange(3 * len(t)).reshape(-1, 3), mat="C_Black").aged(0, 0), 0.024)


# --- roof, posts, floor ----------------------------------------------------------------------------------------------------------------------------------------------------------------
def roof():
    xs, ys = np.linspace(-0.520, 0.520, 27), np.linspace(-0.044, -1.880, 34)
    grid = np.array([[(x, y * (1 - 0.040 * (abs(x) / 0.52) ** 2.5), 0.45) for y in ys] for x in xs])      # its end follows the rear window
    skin = car.shell.lining(grid, (0, 0, 1), 0.024, smooth=6).lifted(wave(0.0010, 0.30, 41))
    car.add("Cabin_Roof", panel(skin, skin.whole(0.001, 0.02), (), 0.001, 0.004, 0.036, mat="C_Lining"), 0.085)
    # The header over the windscreen, the visors, the lamp.
    X_ = np.linspace(-0.505, 0.505, 25)
    edge = lambda x: (0.036 - 0.078 * abs(x) ** 2.0 - 0.010 * float(ease(abs(x), 0.43, 0.51)), 0.6360 - 0.072 * abs(x) ** 2.2 - 0.010 * float(ease(abs(x), 0.43, 0.51)))
    cage = [[(x, edge(x)[0] + 0.006, edge(x)[1] + 0.002), (x, edge(x)[0] - 0.006, edge(x)[1] - 0.012), (x, edge(x)[0] - 0.060, edge(x)[1] - 0.004), (x, edge(x)[0] - 0.115, edge(x)[1] + 0.022)] for x in X_]
    head = loft(cage, [0, 0.008, 0.03, 0], 0.010, (0, -0.6, 0.2)).lifted(wave(0.0004, 0.12, 42))
    car.add("Cabin_Roof", panel(head, head.whole(0.001, 0.004), (), 0.001, 0.004, 0.019, mat="C_Lining"), 0.045)
    lamp_ = plate(rounded([(-0.085, -0.036), (0.085, -0.036), (0.070, 0.036), (-0.070, 0.036)], 0.012), 0.014, 0.004, mat="C_Trim").at(frame((0, -0.130, 0.6500), (0, 0.10, -1), (0, -1, -0.10))) + plate(box2(0.052, 0.040, 0.006), 0.004, 0.0015, mat="C_Legend").at(frame((0, -0.130, 0.6480), (0, 0.10, -1), (0, -1, -0.10)))
    car.add("Cabin_Roof", lamp_)
    for s in (-1, 1):
        # Over the door and the rear side window: the lining's rail, the door opening's rubber, the windows' black edge.
        y = np.linspace(-0.045, -1.620, 46)
        h = np.interp(-y, [0.045, 0.085, 0.174, 0.35, 0.55, 0.76, 0.82, 1.0, 1.2, 1.4, 1.5, 1.62], [0.586, 0.599, 0.608, 0.615, 0.618, 0.616, 0.621, 0.624, 0.620, 0.610, 0.599, 0.570])
        q = np.interp(-y, [0.045, 0.085, 0.174, 0.35, 0.76, 1.0, 1.2, 1.4, 1.5, 1.62], [0.586, 0.580, 0.578, 0.577, 0.578, 0.575, 0.574, 0.571, 0.574, 0.580])

        def under(x, y_, low):
            """Just over the lining's skin, so that the rail runs out behind it."""
            hit = car.shell.ray((x, y_, 0.45), (0, 0, 1), "paint", True)
            return max(low, hit[1][2] - 0.019) if hit else low
        cage = [[(s * (o_ - 0.030), a, b + 0.004), (s * (o_ - 0.044), a, b - 0.002), (s * (o_ - 0.076), a, b + 0.020), (s * (o_ - 0.112), a, under(s * (o_ - 0.112), a, b + 0.045))] for a, b, o_ in zip(y, h, q)]
        rail = loft(cage, [0, 0.008, 0.03, 0], 0.012, (0, -0.4, 0.2)).lifted(wave(0.0002, 0.16, 43))
        car.add("Cabin_Roof", panel(rail, rail.whole(0.001, 0.003), (), 0.001, 0.003, 0.028, mat="C_Lining"), 0.070)
        f = y > -0.78
        car.add("Cabin_Roof", bulb(np.stack([s * (q - 0.030), y, h - 0.002], 1)[f], np.tile(unit((-s * 0.72, 0, -0.70)), (f.sum(), 1)), 0.0070, 0.006), 0.045)
        cover = loft(np.stack([np.stack([s * (q - 0.022), y, h + 0.004], 1), np.stack([s * (q - 0.026), y, h - 0.003], 1), np.stack([s * (q - 0.004), y, h - 0.006], 1), np.stack([s * (q + 0.004), y, h - 0.001], 1)], 1), [0, 0.003, 0.003, 0], 0.010, (0, -0.4, 0.2))
        car.add("Cabin_Roof", cover.sheet(0.024, "C_Rubber"), 0.060)
        # The post behind the door: light above the belt line, black below; its belt.
        zs = np.array([0.660, 0.612, 0.520, 0.400, 0.300, 0.238])
        out = np.interp(-zs, [-0.66, -0.612, -0.555, -0.425, -0.30, -0.238], [0.540, 0.566, 0.606, 0.668, 0.720, 0.744])
        for zz, oo, m in ((zs, out, "C_Post"), (np.array([0.244, 0.120, 0.0, -0.150, -0.310]), np.full(5, 0.735), "C_Lower")):
            cage = [[(s * (o_ + 0.006), -0.668, h_), (s * (o_ - 0.020), -0.676, h_), (s * (o_ - 0.026), -0.798, h_), (s * (o_ + 0.006), -0.806, h_)] for o_, h_ in zip(oo, zz)]
            post = loft(cage, [0, 0.008, 0.012, 0], 0.012, (0, -0.4, 0.2)).lifted(wave(0.0004, 0.12, 44))
            car.add("Cabin_Roof", panel(post, post.whole(0.001, 0.003), (), 0.001, 0.003, 0.026, mat=m), 0.062)
        up_, low_ = np.array([s * 0.578, -0.728, 0.500]), np.array([s * 0.690, -0.700, -0.260])
        belt = sweep(dense(np.array([up_, low_]), 0.03), box2(0.0470, 0.0014, 0.0005, 2), up=(-s, 0, 0.1), mat="C_Belt")
        ear = plate(rounded([(-0.032, -0.020), (0.032, -0.020), (0.022, 0.020), (-0.022, 0.020)], 0.006), 0.012, 0.003, mat="C_Plastic").at(frame(up_ + (-s * 0.006, 0, 0.004), (-s, 0, -0.30), (0, 0, 1)))
        car.add("Cabin_Roof", belt + ear, 0.070)
        # The post's back, where the rear side window begins.
        back_ = strip([[(s * (0.7406 - 0.42 * (z_ - 0.27)), -0.7890, z_), (s * (0.690 - 0.42 * (z_ - 0.27)), -0.7890, z_)] for z_ in (0.255, 0.330, 0.400, 0.470, 0.540)], mat="C_Rubber")
        car.add("Cabin_Roof", both(back_, (0, 0.002, 0)), 0.090)
        # Behind the rear side window: the last post's trim, round to the rear window.
        rows = [(0.262, ((0.724, -1.585), (0.721, -1.70), (0.699, -1.88), (0.662, -2.045))), (0.360, ((0.694, -1.580), (0.690, -1.70), (0.666, -1.86), (0.620, -2.015))), (0.460, ((0.648, -1.560), (0.643, -1.69), (0.620, -1.83), (0.573, -1.950))),
                (0.550, ((0.602, -1.520), (0.597, -1.65), (0.575, -1.78), (0.533, -1.880))), (0.620, ((0.562, -1.470), (0.554, -1.60), (0.535, -1.72), (0.498, -1.830))), (0.680, ((0.512, -1.430), (0.505, -1.58), (0.492, -1.70), (0.452, -1.790)))]
        back = loft([[(s * a, b, z_) for a, b in p_] for z_, p_ in rows], [0, 0.05, 0.05, 0], 0.016, (0, -1.2, 0.45)).lifted(wave(0.0004, 0.2, 45))
        car.add("Cabin_Roof", panel(back, back.whole(0.001, 0.003), (), 0.001, 0.004, 0.034, mat="C_Trim"), 0.090)
    for s in (-1, 1):                                                                 # the sun visors, folded up: they need the whole roof over them
        visor_under(car, "Cabin_Roof", s * 0.112, s * 0.458, -0.180, -0.032, 0.017, rod="C_Plastic", seed=15 + s)


def floor():
    prof = [(-1.02, -0.300, -0.15), (-0.70, -0.345, -0.18), (-0.30, -0.345, -0.18), (0.10, -0.345, -0.180), (0.30, -0.342, -0.185), (0.44, -0.290, -0.170), (0.55, -0.150, -0.110), (0.610, 0.020, 0.040), (0.635, 0.200, 0.205), (0.640, 0.292, 0.292)]
    # Towards the doors the bulkhead stays under the dash's ends: the windscreen's foot comes back there.
    at_ = lambda x, y, z: (x, min(y, 0.560 if abs(x) < 0.71 else 0.500), min(z, 0.190))
    cage = [[at_(-0.735, y, z + 0.100), at_(-0.700, y, z), (-0.560, min(y, 0.600), min(z, 0.250)), (-0.128, y, z), (-0.106, y, t), (0.106, y, t), (0.128, y, z), (0.560, min(y, 0.600), min(z, 0.250)), at_(0.700, y, z), at_(0.735, y, z + 0.100)] for y, z, t in prof]
    skin = loft(cage, [0, 0.03, 0.05, 0.035, 0.03, 0.03, 0.035, 0.05, 0.03, 0], 0.016, ABOVE).lifted(wave(0.0016, 0.18, 51))
    car.add("Cabin_Floor", skin.sheet(0.042, "C_Carpet"), 0.080)
    for s in (-1, 1):
        sill = loft([[(s * 0.752, y, -0.345), (s * 0.752, y, -0.236), (s * 0.705, y, -0.236), (s * 0.688, y, -0.342)] for y in np.linspace(0.50, -0.80, 14)], [0, 0.006, 0.012, 0], 0.014, ABOVE)
        car.add("Cabin_Floor", panel(sill, sill.whole(0.001, 0.003), (), 0.001, 0.003, 0.035, mat="C_Lower"), 0.090)
        kick = loft([[(s * 0.712, y, z) for z in np.linspace(-0.345, 0.200, 6)] for y in np.linspace(0.36, 0.56, 6)], 0.004, 0.02, (0, 0.4, 0.0))
        car.add("Cabin_Floor", kick.sheet(0.04, "C_Carpet"), 0.090)
        mat_ = skin.lifted(Lift(lambda uv: 0.0045 + 0 * uv[:, 0]), wave(0.0012, 0.15, 52 + s))
        o = ccw(np.array([skin.drop([(s * 0.400 + a, b, 0.2)])[0] for a, b in dense(rounded([(-0.235, -0.240), (0.235, -0.240), (0.225, 0.270), (0.060, 0.270), (0.030, 0.300), (-0.190, 0.300)], 0.035), 0.03, True)]))
        car.add("Cabin_Floor", panel(mat_, o, (), 0.0030, 0.005, 0.032, mat="C_Carpet").tint(0.80), 0.080)
        car.add("Cabin_Floor", pipe(mat_.at(np.vstack([offset(o, -0.002), offset(o, -0.002)[:1]]), 0.0010), 0.0032, 8, mat="C_Belt").tint(3.4), 0.080)
    # Aluminium pedals with the maker's pattern of rubber, the foot rest beside them.
    for x, h, w_, t_ in ((X - 0.070, -0.140, 0.060, 0.086), (X + 0.030, -0.140, 0.066, 0.080), (X + 0.120, -0.165, 0.050, 0.130)):
        F = frame((x, 0.395, h), (0, -1.0, 0.42), (0, 0.42, 1.0))
        dots = [rounded(ccw(np.array([(a - 0.0085, b - 0.003), (a - 0.001, b - 0.0065), (a + 0.0085, b - 0.001), (a + 0.0070, b + 0.0035), (a, b - 0.0005), (a - 0.0080, b + 0.0025)])), 0.0014, True, 3) for a in (-w_ * 0.20, w_ * 0.20) for b in np.arange(-t_ / 2 + 0.013, t_ / 2 - 0.008, 0.0185)]
        car.add("Cabin_Floor", (plate(box2(w_, t_, 0.012), 0.004, 0.0012, dots, mat="C_Satin") + sheet2(box2(w_ - 0.004, t_ - 0.004), mat="C_Rubber", z=-0.0046)).at(F) + pipe(np.array([(x, 0.401, h), (x, 0.470, h + 0.090), (x, 0.500, h + 0.230)]), 0.0080, 12, mat="C_Plastic", up=(1, 0, 0)), 0.08)
    F = frame((X - 0.225, 0.430, -0.215), (0, -0.62, 1.0), (0, 1.0, 0.62))
    dots = [rounded(ccw(np.array([(a - 0.0105, b - 0.004), (a - 0.001, b - 0.0080), (a + 0.0105, b - 0.001), (a + 0.0090, b + 0.0045), (a, b - 0.0005), (a - 0.0100, b + 0.0035)])), 0.0016, True, 3) for a, b in [(-0.012, -0.092), (0.012, -0.066), (-0.012, -0.040), (0.012, -0.014), (-0.012, 0.012), (0.012, 0.038), (-0.012, 0.064), (0.012, 0.090)]]
    car.add("Cabin_Floor", (plate(rounded([(-0.032, -0.115), (0.032, -0.115), (0.034, 0.115), (-0.034, 0.115)], 0.012), 0.004, 0.0012, dots, mat="C_Satin") + sheet2(box2(0.058, 0.222), mat="C_Rubber", z=-0.0046)).at(F), 0.08)


# --- seats: black leather shells with the head rest grown in ------------------------------------------------------------------------------------------------------------------------------
def cushioned(skin, cuts, ends, seams, seed, edges, fine=True):
    """A seat's cover: a middle and two bolsters sewn together along v = cuts(u), cross seams in the middle, a flat double seam beside the joints."""
    (a, b), (u0, u1) = cuts, ends
    n = np.linspace(u0, u1, 60)
    A, B = np.c_[n, a(n)], np.c_[n, b(n)]
    made = []
    skin = skin.lifted(wave(0.0018, 0.16, seed), wave(0.0006, 0.05, seed + 1))
    cross = [np.array([(u, float(a(u)) + 0.004), (u, float(b(u)) - 0.004)]) for u in seams]
    r = np.random.default_rng(seed)
    folds = []
    for u in seams:
        for k in range(9):
            v = float(a(u)) + (float(b(u)) - float(a(u))) * (0.10 + 0.80 * r.random())
            e = 1 if r.random() < 0.5 else -1
            t = 0.02 + 0.05 * r.random()
            folds.append([(u + e * 0.004, v), (u + e * t * 0.6, v + 0.010 * (r.random() - 0.5)), (u + e * t, v + 0.028 * (r.random() - 0.5))])
    middle = skin.lifted(*[groove(c, 0.0050, 0.0070) for c in cross], *([creases(folds, 0.0016, 0.0060)] if fine else []))
    o = ccw(np.vstack([A[1:-1] + (0, 0.0007), B[1:-1][::-1] - (0, 0.0007)]))
    made.append(panel(middle, rounded(o, 0.006), (), 0.0040, 0.012, 0.016 if fine else 0.026, arc=4 if fine else 3, mat="C_Seat"))
    lo, hi = edges
    for line, v, e in ((A, lo, -1), (B, hi, 1)):
        q = ccw(np.vstack([line[1:-1] + (0, 0.0007 * e), np.c_[line[1:-1][::-1, 0], np.full(len(line) - 2, v)]]))
        seam = line[2:-2] + (0, e * 0.0100)
        made.append(panel(skin.lifted(groove(seam, 0.0014, 0.0022)), rounded(q, 0.006), (), 0.0040, 0.012, 0.018 if fine else 0.030, arc=4 if fine else 3, mat="C_Seat").shift_uv(v, 0.03))
        if fine:
            made.append(stitches(skin, line[2:-2] + (0, e * 0.0068), 0.0100, 0.0070, 0.0008, seed=seed + e))
    return Geo.join(made)


def badge_plate():
    """The seats' sewn-on sign: an R behind three little flags."""
    R_ = text("R", 0.026, "arialbi" if os.path.exists("C:/Windows/Fonts/arialbi.ttf") else "arialbd", mat="C_Thread", z=0.0).scale(1.15, 1, 1).move(0.010, 0)
    flags = [sheet2(moved2(ccw(np.array([(-0.0060, -0.0032), (0.0050, -0.0040), (0.0062, 0.0030), (-0.0050, 0.0040)])), x, y), mat="C_Thread") for x, y in ((-0.0170, 0.0060), (-0.0115, -0.0015), (-0.0185, -0.0090))]
    return (R_ + Geo.join(flags)).tint(2.2)


def seat(s):
    O_ = np.array([s * 0.332, -0.368, -0.140])
    rows = []
    for y, z, b, w in ((0.365, -0.115, 0.004, 0.235), (0.374, -0.052, 0.012, 0.244), (0.354, 0.008, 0.026, 0.252), (0.300, 0.030, 0.044, 0.258), (0.200, 0.022, 0.066, 0.264), (0.080, 0.002, 0.080, 0.266), (-0.040, -0.018, 0.082, 0.264), (-0.100, -0.026, 0.074, 0.258)):
        rows.append([(-w - 0.012, y, z - 0.085), (-w, y, z + b * 0.72), (-w + 0.052, y, z + b), (-0.150, y, z + 0.006), (0.0, y, z - 0.003), (0.150, y, z + 0.006), (w - 0.052, y, z + b), (w, y, z + b * 0.72), (w + 0.012, y, z - 0.085)])
    skin = loft(np.array(rows) + O_, [0, 0.034, 0.038, 0.034, 0.2, 0.034, 0.038, 0.034, 0], 0.012, ABOVE)
    find = lambda x, y, z: skin.find(O_ + (x, y, z))
    lo, hi = sorted((find(-0.152, 0.10, 0.012)[1], find(0.152, 0.10, 0.012)[1]))
    seams = [find(0.0, y, z)[0] for y, z in ((0.045, -0.002),)]
    flat_ = lambda v: (lambda u: v + 0 * np.asarray(u, float))
    car.add("Cabin_Seats", cushioned(skin, (flat_(lo), flat_(hi)), (0.003, skin.U - 0.003), seams, 60 + s, (0.002, skin.V - 0.002)), 0.044)
    # The back runs up into the head rest: shoulders, a narrower neck, a broad head.
    rows = []
    for h, y, b, w, m in ((0.020, -0.130, 0.056, 0.246, 0.140), (0.090, -0.148, 0.082, 0.266, 0.142), (0.200, -0.180, 0.104, 0.276, 0.146), (0.310, -0.222, 0.098, 0.270, 0.146), (0.400, -0.258, 0.066, 0.246, 0.140), (0.460, -0.284, 0.040, 0.206, 0.126), (0.520, -0.304, 0.026, 0.168, 0.112),
                          (0.590, -0.318, 0.022, 0.150, 0.104), (0.670, -0.330, 0.018, 0.140, 0.098), (0.735, -0.346, 0.010, 0.126, 0.090), (0.768, -0.372, 0.000, 0.110, 0.080), (0.776, -0.410, -0.006, 0.102, 0.074)):
        rows.append([(w + 0.006, y - 0.060, h), (w, y + b * 0.70, h), (w - 0.044 * min(1, w / 0.24), y + b, h), (m - 0.004, y + 0.005, h), (0.0, y - 0.004, h), (-m + 0.004, y + 0.005, h), (-w + 0.044 * min(1, w / 0.24), y + b, h), (-w, y + b * 0.70, h), (-w - 0.006, y - 0.060, h)])
    skin = loft(np.array(rows) + O_, [0, 0.032, 0.036, 0.034, 0.2, 0.034, 0.036, 0.032, 0], 0.012, (O_[0], 2.5, 0.4))
    side = []
    for e in (-1, 1):
        q = np.array([skin.find(O_ + (e * (r_[4] + 0.002), r_[1] + 0.008, r_[0])) for r_ in ((0.020, -0.130, 0, 0, 0.140), (0.090, -0.148, 0, 0, 0.142), (0.200, -0.180, 0, 0, 0.146), (0.310, -0.222, 0, 0, 0.146), (0.400, -0.258, 0, 0, 0.140), (0.460, -0.284, 0, 0, 0.126), (0.520, -0.304, 0, 0, 0.112), (0.590, -0.318, 0, 0, 0.104), (0.670, -0.330, 0, 0, 0.098), (0.735, -0.346, 0, 0, 0.090))])
        q = q[np.argsort(q[:, 0])]
        side.append((q[:, 1].mean(), lambda u, q=q: np.interp(u, q[:, 0], q[:, 1])))
    side.sort(key=lambda t: t[0])
    seams = [skin.find(O_ + (0.0, y, h))[0] for h, y in ((0.170, -0.172), (0.455, -0.284))]
    car.add("Cabin_Seats", cushioned(skin, (side[0][1], side[1][1]), (0.003, skin.U - 0.003), seams, 70 + s, (0.002, skin.V - 0.002), False), 0.060)
    v = skin.find(O_ + (0.0, -0.236, 0.340))
    up_ = 0.0 if skin.frame(*v)[2, 1] > 0.5 else (90.0 if skin.frame(*v)[2, 0] < 0 else -90.0)
    f = skin.frame(*v)
    f = frame(f[:3, 3] + f[:3, 2] * 0.0012, f[:3, 2], (0, 0, 1))
    pad_ = panel(Plane(f), rounded([(-0.036, -0.027), (0.036, -0.027), (0.036, 0.027), (-0.036, 0.027)], 0.012), (), 0.0010, 0.004, 0.012, mat="C_Belt")
    car.add("Cabin_Seats", pad_ + badge_plate().move(0, 0, 0.0004).at(f), 0.030)
    # Its shell behind, the base, the wheel for the back.
    rows = [[(-w, y0, h), (-w + 0.004, y1, h), (w - 0.004, y1, h), (w, y0, h)] for h, y0, y1, w in ((-0.060, -0.165, -0.225, 0.236), (0.090, -0.206, -0.268, 0.272), (0.250, -0.255, -0.332, 0.282), (0.400, -0.315, -0.388, 0.252), (0.470, -0.345, -0.408, 0.208), (0.540, -0.362, -0.422, 0.168), (0.680, -0.388, -0.440, 0.146), (0.770, -0.404, -0.446, 0.112), (0.782, -0.404, -0.424, 0.104))]
    shell = loft(np.array(rows) + O_, [0, 0.030, 0.030, 0], 0.014, (O_[0], -2.5, 0.3)).lifted(wave(0.0012, 0.2, 75))
    car.add("Cabin_Seats", shell.sheet(0.024, "C_Seat") + shell.lifted(Lift(lambda uv: -0.003 + 0 * uv[:, 0])).sheet(0.05, "C_Seat").flip(), 0.06)
    for e in (-1, 1):
        F = frame(O_ + (e * 0.268, 0.085, -0.110), (e, 0, 0), (0, 0, 1))
        fwd = 1 if F[1, 0] > 0 else -1                                                # the face's x to the front, or to the back
        out = rounded(ccw(np.array([(-0.262, -0.080), (0.245, -0.085), (0.300, 0.000), (0.240, 0.030), (0.060, 0.012), (-0.225, 0.034), (-0.272, 0.0)]) * (fwd, 1)), 0.024)
        cover = plate(out, 0.024, 0.007, step=0.05, mat="C_Plastic").at(F)
        wheel_ = lathe(bent([(0.030, 0.0), (0.0290, 0.020), (0.0230, 0.022), (0.0, 0.0215)], 0.002, 3), 48, mat="C_Plastic", wobble=lambda a_, r, z: r - 0.0006 * (0.5 + 0.5 * np.cos(30 * a_)) * (r > 0.0285)).at(frame(O_ + (e * 0.2660, -0.135, -0.050), (e, 0, 0), (0, 0, 1)))
        car.add("Cabin_Seats", cover + wheel_, 0.07)
        car.add("Cabin_Seats", sweep(np.array([(O_[0] + e * 0.205, y, -0.328) for y in (-0.60, -0.40, -0.20, 0.0)]), box2(0.036, 0.030, 0.003, 1), up=(0, 0, 1), mat="C_Satin").tint(0.35), 0.1)
    buckle = sweep(np.array([O_ + (-s * 0.272, -0.09, -0.110), O_ + (-s * 0.278, -0.07, 0.0), O_ + (-s * 0.280, -0.06, 0.066)]), box2(0.030, 0.014, 0.003), up=(0, 1, 0), mat="C_Plastic") + block(0.018, 0.022, 0.004, 0.002, 0.001, mat="C_Legend").tint(1.0, 0.06, 0.03).at(frame(O_ + (-s * 0.280, -0.054, 0.064), (0, 0.25, 1), (0, 1, 0)))
    car.add("Cabin_Seats", buckle, 0.02)


def rear_bench():
    line = [(-0.830, -0.250), (-0.818, -0.112), (-0.870, -0.085), (-1.060, -0.112), (-1.230, -0.130), (-1.280, -0.080), (-1.350, 0.130), (-1.430, 0.330), (-1.460, 0.372), (-1.520, 0.368)]
    cage = [[(x, y - 0.02 * abs(x) ** 2, z + (0.012 if 0.22 < abs(x) < 0.45 else 0.020) * (1 if 1 < i < 8 else 0)) for i, (y, z) in enumerate(line)] for x in (-0.665, -0.610, -0.450, -0.300, -0.100, 0.100, 0.300, 0.450, 0.610, 0.665)]
    skin = loft(cage, [0, 0.03, 0.05, 0.3, 0.05, 0.03, 0.3, 0.03, 0.025, 0], 0.016, ABOVE).lifted(wave(0.0022, 0.2, 81))
    u = [skin.find((x, -1.06, -0.10))[0] for x in (-0.150, 0.150)]
    skin = skin.lifted(*[groove(np.array([(k, 0.05), (k, skin.V - 0.06)]), 0.005, 0.007) for k in u])
    car.add("Cabin_Seats", panel(skin, skin.whole(0.002, 0.004), (), 0.002, 0.004, 0.026, mat="C_Seat"), 0.065)
    for x in (-0.36, 0.36):
        H = frame((x, -1.475, 0.445), (0, 1, 0.12), (0, -0.12, 1))
        car.add("Cabin_Seats", slab(rounded([(-0.125, -0.062), (0.125, -0.062), (0.108, 0.062), (-0.108, 0.062)], 0.036, True, 8), -0.036, 0.036, 0.024).mesh(0.0068, "C_Seat").at(H), 0.06)
    behind = lambda x, z: car.shell.ray((x, -1.62, z), (0, -1, 0), "glass", True)[1][1]     # the rear window over a point
    rows = []
    for t in np.linspace(-1, 1, 19):                                                    # the shelf ends where the window does, a finger before the glass
        x = 0.628 * t
        y = behind(x, 0.345) + 0.020
        rows.append([(0.690 * t, -1.500, 0.330), (0.690 * t, -1.514, 0.352), (0.680 * t, -1.800, 0.352), (x, y, 0.350), (x, y - 0.004, 0.318)])
    shelf_ = loft(rows, [0, 0.008, 0.05, 0.006, 0], 0.016, ABOVE).lifted(wave(0.001, 0.2, 83))
    car.add("Cabin_Floor", panel(shelf_, shelf_.whole(0.002, 0.004), (), 0.001, 0.003, 0.030, mat="C_Carpet").tint(0.72), 0.11)
    for s in (-1, 1):                                                                 # the ledge that carries it: through the side window's corner one would look into the boot
        side = np.array([(s * a, b) for a, b in ((0.700, -1.470), (0.690, -1.560), (0.680, -1.800), (0.655, -1.940), (0.630, -2.030))])
        ledge = strip([np.c_[side, np.full(len(side), z_)] for z_ in (0.349, 0.225, 0.100)], mat="C_Carpet").tint(0.6)
        car.add("Cabin_Floor", both(ledge, (-0.002, 0, 0)), 0.05)
        end = np.array([(s * a, b) for a, b in ((-1.328, 0.044), (-1.362, 0.142), (-1.440, 0.340), (-1.470, 0.370), (-1.530, 0.364), (-1.530, 0.040), (-1.325, 0.040))])
        car.add("Cabin_Seats", sheet2(ccw(end), mat="C_Seat").at(frame((s * 0.664, 0, 0), (s, 0, 0), (0, 0, 1))), 0.06)      # the bench's end
    for s in (-1, 1):                                                                 # the side trims behind the doors
        z = lambda y: 0.272 + 0.010 * (-(y + 0.80))
        cage = [[(s * 0.752, y, z(y) - 0.004), (s * 0.708, y, z(y) - 0.001), (s * 0.700, y, z(y) - 0.10), (s * 0.690, y, -0.040), (s * 0.704, y, -0.300)] for y in np.linspace(-0.780, -1.640, 14)]
        card = loft(cage, [0, 0.022, 0.02, 0.05, 0], 0.014, ABOVE).lifted(wave(0.0007, 0.15, 84))
        cut = card.find((s * 0.700, -1.1, 0.172))[1]
        for lo, hi in ((0.002, cut - 0.0005), (cut + 0.0005, card.V - 0.002)):
            high_ = card.at([[card.U / 2, (lo + hi) / 2]])[0][2] > 0.17
            car.add("Cabin_Door_L" if s < 0 else "Cabin_Door_R", panel(card, rect(0.002, lo, card.U - 0.002, hi, 0.003), (), 0.0014, 0.006, 0.030, mat="C_Skin" if high_ else "C_Hide"), 0.070)



def foot_band():
    """The black border printed on the windscreen's foot, 4 cm high: it hides the wipers' trough and the bonnet's end as the real one does."""
    xs, ys, heights = np.linspace(-0.690, 0.690, 70), np.arange(0.36, 0.70, 0.008), (0.284, 0.296, 0.309, 0.322)
    Y = np.full((len(heights), len(xs)), np.nan)
    for j, x in enumerate(xs):
        h = np.array([car.shell.glass_over(x, y) or np.nan for y in ys])
        k = ~np.isnan(h)
        if k.sum() > 5:
            h, y = h[k], ys[k]
            Y[:, j] = [float(np.interp(-z, -h, y)) if z > h[-1] else y[-1] + (h[-1] - z) / 0.73 for z in heights]
    rows = []
    for z, y in zip(heights, Y):
        ok = ~np.isnan(y)
        y = np.interp(xs, xs[ok], y[ok])
        y[1:-1] = 0.25 * y[:-2] + 0.5 * y[1:-1] + 0.25 * y[2:]
        rows.append(np.stack([xs, y - 0.007, np.full(len(xs), z)], 1))
    # Enamel, not a hole: beside the sunlit road it is twelve times darker in a photograph; among the dash's own parts it was three hundred times darker, for the occlusion counts the dash under it.
    car.add("Cabin_Band", both(strip(rows, mat="C_Dark").tint(1.4), (0, 0.002, 0)).aged(0, 0), 0.060)


def hatch():
    """The black border printed on the rear window: from outside it hides where the linings and the shelf end, from inside it is the tailgate's frame."""
    p = evenly(rounded([(-0.662, 0.306), (0.662, 0.306), (0.524, 0.668), (-0.524, 0.668)], [0.050, 0.050, 0.042, 0.042], True, 10), 0.012, True)
    n = (offset(p, -0.001) - p) / 0.001                                                 # into the window
    wide = 0.044 + 0.016 * np.clip(n[:, 1], 0, 1) ** 2 + 0.014 * np.clip(-n[:, 1], 0, 1) ** 2

    def depth(x, z):
        """The window's inner face over a point; past its edge it is carried on (it leans 0.8 a metre)."""
        for k in (1.0, 0.98, 0.96, 0.93, 0.90, 0.85, 0.80):
            z_ = 0.47 + (z - 0.47) * k
            hit = car.shell.ray((x * k, -1.62, z_), (0, -1, 0), "glass", True)
            if hit:
                return hit[1][1] + 0.8 * (z - z_) + 0.0035
        return -2.0
    rows = []
    for k in (0.0, 0.34, 0.67, 1.0):
        q = p + n * (wide * k)[:, None]
        rows.append(np.stack([q[:, 0], [depth(*v) for v in q], q[:, 1]], 1))
    skin = strip(rows, True, mat="C_Dark").tint(0.15)
    car.add("Cabin_Roof", both(skin, (0, 0.002, 0)), 0.090)
    x = np.linspace(-0.655, 0.655, 41)                                                  # the tailgate's lining under it, against looks into the boot
    y = np.array([depth(k, 0.320) for k in x])
    lip = strip([np.stack([x, y + b_, np.full(41, c_)], 1) for b_, c_ in ((0.0, 0.318), (0.0, 0.302), (0.045, 0.282), (0.060, 0.120))], mat="C_Dark").tint(0.5)
    car.add("Cabin_Roof", both(lip, (0, 0.002, -0.001)), 0.090)


if "count" in sys.argv:                                         # which function spends how many triangles
    import inspect
    _add, _spent = car.add, {}

    def _counted(node, geo, *a, **k):
        f = inspect.stack()[1]
        name = f"{f.function}:{f.lineno} {node}"
        _spent[name] = _spent.get(name, 0) + len(geo.split(k.get("size", a[0] if a else 0.015)).T)
        return _add(node, geo, *a, **k)
    car.add = _counted


def build():
    skin, rim_ = dash()
    instruments()
    tunnel(rim_)
    car.steering(W, wheel())
    column()
    lower()
    stack()
    console()
    rear_mirror()
    for s in (-1, 1):
        pillar(s)
        door(s)
    roof()
    foot_band()
    hatch()
    floor()
    for s in (-1, 1):
        seat(s)
    rear_bench()


build()
if "count" in sys.argv:
    log(f"{sum(_spent.values())} triangles without the wheel and the needles")
    for k, v in sorted(_spent.items(), key=lambda q: -q[1])[:45]:
        log(f"{v:8} {k}")
    sys.exit()
car.sees({"speed": (shifted(D, APART, 0, -0.004), BIG), "revs": (shifted(D, -APART, 0, -0.004), BIG), "water": (shifted(D, -SMALL, 0.040), 0.017), "fuel": (shifted(D, SMALL, 0.040), 0.017), "gear": (shifted(D, 0, -0.0268), 0.011),
          "odo": (shifted(D, APART, -0.0325), 0.014), "clock": (shifted(D, -APART, -0.0325), 0.012)})
car.slice(x=X, name="new", low=(-0.4, -0.35), high=(0.8, 0.75))
car.slice(x=0.001, name="mid", low=(-0.5, -0.35), high=(0.8, 0.75))
car.slice(z=0.25, name="plan", low=(-0.8, -0.65), high=(0.8, 0.7))
car.slice(y=0.05, name="door", low=(-0.85, -0.40), high=(0.05, 0.75))
tuck(car, nodes="Cabin_(Door|Roof)", only=[((-0.75, -2.20, 0.22), (0.75, -1.75, 0.70))]                                          # the border of the rear window over the tailgate's paint,
     + [((x[0], -1.66, 0.25), (x[1], -1.50, 0.29)) for x in ((-0.77, -0.69), (0.69, 0.77))]                                  # the side trims' rear ends,
     + [((x[0], -1.76, 0.65), (x[1], -1.56, 0.70)) for x in ((-0.53, -0.47), (0.47, 0.53))])                                 # the roof's trim; the doors' tops are to lie over the paint's edge
car.finish(occlusion=not QUICK, windows=1.0, floor=0.12, floors={"Cabin_Band": 1.0})
