"""The wild animals as tubes: how an elk, a pronghorn and a bison are built (their measures in metres, taken from photographs of the National Park Service in the public domain), how each stands, grazes, walks and
lies, and where which colour of the coat sits. animals_make.py takes the skins off these.

Axes: x to the nose, y up, z to the animal's right. Every animal is built half way between two attitudes of its neck and head (its head down in the grass and its head up, say) and carried from there to either:
the neck is a line that is bent, everything near it goes with the line's own frames, the head goes as a whole.
"""
import math

import numpy as np

from animals_shape import Tube, curve, horn, leaf, smooth, unit

S_KNOTS = (0.0, 0.3, 0.65, 1.0)     # where along the neck its slope and its turn are given


def neck_line(base, length, pitch, yaw, n=25):
    """The neck's axis and frames for slopes and turns in degrees at S_KNOTS: points, along, up, aside."""
    s = np.linspace(0, 1, n)
    p, y = np.radians(curve(S_KNOTS, pitch, s)), np.radians(curve(S_KNOTS, yaw, s))
    t = np.stack([np.cos(p) * np.cos(y), np.sin(p), np.cos(p) * np.sin(y)], 1)
    u = np.stack([-np.sin(p) * np.cos(y), np.cos(p), -np.sin(p) * np.sin(y)], 1)
    c = np.vstack([np.zeros(3), np.cumsum((t[1:] + t[:-1]) / 2, 0)]) * length / (n - 1) + np.asarray(base, float)
    return c, t, u, np.cross(t, u)


def frame(pitch, yaw, roll=0.0):
    """Columns along, up, aside of a head that points up by pitch, to the right by yaw and leans to the right by roll (degrees)."""
    p, y, r = np.radians([pitch, yaw, roll])
    t = np.array([math.cos(p) * math.cos(y), math.sin(p), math.cos(p) * math.sin(y)])
    u = np.array([-math.sin(p) * math.cos(y), math.cos(p), -math.sin(p) * math.sin(y)])
    s = np.cross(t, u)
    u, s = u * math.cos(r) + s * math.sin(r), s * math.cos(r) - u * math.sin(r)
    return np.stack([t, u, s], 1)


class Attitude:
    """The neck's slopes and turns, the head's own direction (degrees against the ground), how far the forehand sinks (metres) and how much the neck is stretched."""

    def __init__(self, pitch, yaw=(0, 0, 0, 0), head=(-30, 0, 0), sink=0.0, long=1.0):
        self.pitch, self.yaw, self.head, self.sink, self.long = np.array(pitch, float), np.array(yaw, float), np.array(head, float), sink, long

    def between(self, other, t=0.5):
        return Attitude(*(getattr(self, k) + (getattr(other, k) - getattr(self, k)) * t for k in ("pitch", "yaw", "head", "sink", "long")))


class Animal:
    """tubes: the skin's parts; base, length: the neck's line; first, second: the two attitudes. Everything is given in a grown animal's measures; shape: how much of them the legs, the trunk, the neck and the head have
    (a calf is long in the leg and short in the face). lie: the height of the part of the belly that lies on the ground when the animal rests, its folded legs beside it; 0 when it stands."""

    def __init__(self, first, second, base, length, trunk, shape=(1, 1, 1, 1), lie=0.0):
        self.first, self.second, self.middle = first, second, first.between(second)
        self.trunk, self.shape = trunk, shape
        self.down = lie * shape[0]                                    # trunk: x of the hips and of the shoulders, height of the elbows and of the back: where the forehand sinks
        self.base, self.length = self.placed(np.array([base], float))[0], length * shape[2]
        self.tubes = []
        self.loose = []                                              # ears, horns and antlers: (group, points, triangles), closed bodies stuck into the skin

    def placed(self, p):
        """Points in a grown standing animal's measures where this one has them."""
        leg, trunk, elbow = self.shape[0], self.shape[1], self.trunk[2]
        p = np.array(p, float)
        y = p[..., 1]
        p[..., 1] = np.where(y < elbow, y * leg, elbow * leg + (y - elbow) * trunk) - self.down
        p[..., 0] *= trunk
        p[..., 2] *= trunk
        return p

    def grown(self, p):
        """The other way round: for the coats, which are drawn in a grown standing animal's measures."""
        leg, trunk, elbow = self.shape[0], self.shape[1], self.trunk[2]
        p = np.array(p, float)
        y = p[..., 1] + self.down
        p[..., 1] = np.where(y < elbow * leg, y / leg, elbow + (y - elbow * leg) / trunk)
        p[..., 0] /= trunk
        p[..., 2] /= trunk
        return p

    def body(self, group, points, reach, flat=False, **k):
        """A part of the trunk or a leg; flat: the points are given as they lie on the ground, only to be made smaller."""
        points = np.asarray(points, float) * self.shape[1] if flat else self.placed(points)
        return self.add(group, points, np.asarray(reach, float) * self.shape[1], **k)

    def ear(self, root, along, out, length, wide, **k):
        o, f = self.head()
        z = self.shape[3]
        for side in (-1, 1):
            m = np.array((1, 1, side))
            p, t = leaf(np.asarray(root) * m * z, np.asarray(along) * m, np.asarray(out) * m, length * z, wide * z, **k)
            self.loose.append(("ear", o + p @ f.T, t))

    def horn(self, points, radii, group="horn", both=True, **k):
        o, f = self.head()
        for side in (-1, 1) if both else (1,):
            p, t = horn(np.asarray(points, float) * (1, 1, side) * self.shape[3], np.asarray(radii) * self.shape[3], **k)
            self.loose.append((group, o + p @ f.T, t))

    def add(self, *a, **k):
        self.tubes.append(Tube(*a, **k))
        return self.tubes[-1]

    def head(self, at=None):
        a = at or self.middle
        c, t, u, s = neck_line(self.base, self.length * a.long, a.pitch, a.yaw)
        return c[-1], frame(*a.head)

    def on_head(self, group, points, reach, up=(0, 1, 0), **k):
        o, f = self.head()
        points = np.asarray(points, float) * self.shape[3]
        up = np.asarray(up, float)
        k["melt"] = k.get("melt", 0.03) * self.shape[3]
        return self.add(group, o + points @ f.T, np.asarray(reach, float) * self.shape[3], up=up @ f.T, **k)

    def neck(self, reach, knots, **k):
        """reach: rows (up, down, aside) at knots along the neck."""
        a = self.middle
        c, t, u, s = neck_line(self.base, self.length * a.long, a.pitch, a.yaw)
        at = np.linspace(0, 1, len(c))
        thick = np.linspace(self.shape[1], self.shape[3], len(c))[:, None]
        return self.add("neck", c, curve(knots, np.asarray(reach, float), at) * thick, up=u, n=len(c), straight=True, **k)

    def sunk(self, p, sink):
        """How far points sink with the forehand."""
        hip, shoulder, elbow, back = self.trunk
        p = self.grown(p)
        return -sink * self.shape[1] * np.clip((p[:, 0] - hip) / (shoulder - hip), -0.3, 1.25) * smooth(elbow * 0.35, elbow * 1.05, p[:, 1])

    def carried(self, p, s, near, on_head, attitude):
        """Points of the skin made in the middle attitude, in another one: s where along the neck each lies, near how much it goes with the neck (0 the trunk) and on_head how much with the head."""
        out = np.zeros_like(p)
        m, a = self.middle, attitude
        c0, t0, u0, s0 = neck_line(self.base, self.length * m.long, m.pitch, m.yaw)
        c1, t1, u1, s1 = neck_line(self.base, self.length * a.long, a.pitch, a.yaw)
        at = np.linspace(0, 1, len(c0))
        pick = lambda v: np.stack([np.interp(s, at, v[:, k]) for k in range(3)], 1)
        d = p - pick(c0)
        bent = pick(c1) + pick(t1) * (d * unit(pick(t0))).sum(1, keepdims=True) + pick(u1) * (d * unit(pick(u0))).sum(1, keepdims=True) + pick(s1) * (d * unit(pick(s0))).sum(1, keepdims=True)
        o0, f0 = self.head(m)
        o1, f1 = self.head(a)
        turned = (p - o0) @ f0 @ f1.T + o1
        out = p + (bent - p) * near[:, None]
        out = out * (1 - on_head[:, None]) + turned * on_head[:, None]
        out[:, 1] += self.sunk(p, a.sink)
        return out


# ---------------------------------------------------------------- legs
def leg(joints, move, share, lift=0.0):
    """Joints (n, 3) from the body to the hoof for a foot that stands move metres before its place: share says how much of that each joint takes."""
    j = np.array(joints, float)
    j[:, 0] += np.asarray(share) * move
    j[:, 1] += np.asarray(share) ** 2 * lift
    return j


FORE = (0.10, 0.24, 0.62, 0.95, 1.0)            # how much of a step the point of the shoulder, the elbow, the knee, the fetlock and the hoof take
HIND = (0.05, 0.24, 0.66, 0.96, 1.0)
# A stance: how far each foot stands before its place (fore left, fore right, hind left, hind right), metres on a grown elk.
STANCE = {"square": (0.03, -0.05, -0.04, 0.05), "graze": (0.20, -0.20, -0.08, 0.13), "graze2": (-0.13, 0.17, 0.16, -0.12), "graze3": (0.06, -0.10, 0.10, -0.18), "stand": (-0.02, 0.06, -0.17, 0.07), "stand2": (0.05, -0.03, 0.10, -0.10),
          "walk": (0.24, -0.27, -0.30, 0.20), "walk2": (-0.20, 0.26, 0.24, -0.26),
          "amble": (0.08, -0.32, -0.04, 0.42)}


def folded(a, k, name, side, size, thick):
    """A resting animal's legs, measured on an elk (size: another's trunk against it): the forelegs tucked under the breast, the hind ones beside the belly, the lower side's farther out."""
    out = 1.0 + 0.15 * k
    fore = np.array([(0.44, 0.40, 0.10), (0.42, 0.20, 0.165), (0.55, 0.13, 0.165), (0.68, 0.085, 0.150), (0.58, 0.055, 0.155), (0.44, 0.050, 0.160), (0.36, 0.045, 0.165)]) * size
    hind = np.array([(-0.43, 0.42, 0.11), (-0.36, 0.30, 0.17), (-0.18, 0.20, 0.235 * out), (-0.26, 0.15, 0.27 * out), (-0.42, 0.11, 0.285 * out), (-0.54, 0.085, 0.29 * out), (-0.40, 0.055, 0.315 * out), (-0.24, 0.050, 0.335 * out), (-0.16, 0.045, 0.335 * out)]) * size
    # A limb folds back on itself at the knee, the stifle and the hock: a tube of its own from each to the next.
    for part, joints, reach, cuts in (("fore_", fore, thick[0], (0, 3, 6)), ("hind_", hind, thick[1], (0, 2, 5, 8))):
        for i, j in zip(cuts, cuts[1:]):
            a.body(part + name, joints[i:j + 1] * (1, 1, side), np.asarray(reach[i:j + 1]), flat=True, up=(0, 1, 0), melt=0.05 * size, n=6 * (j - i) + 1, cap=0.8, start=i)


def elk(first, second, stance="square", kind="cow", tail=0.0, shape=(1, 1, 1, 1)):
    a = Animal(first, second, (0.36, 1.080, 0.0), 0.83, (-0.46, 0.46, 0.76, 1.3), shape, 0.595 if stance == "lie" else 0.0)
    x = np.array((-0.720, -0.69, -0.61, -0.42, -0.20, 0.0, 0.18, 0.34, 0.49, 0.60, 0.67))
    top = np.array((0.97, 1.065, 1.170, 1.255, 1.268, 1.272, 1.295, 1.318, 1.235, 1.090, 0.98))
    low = np.array((0.87, 0.79, 0.722, 0.665, 0.612, 0.580, 0.588, 0.618, 0.655, 0.715, 0.81)) + (0.018 if kind in ("bull", "spike") else 0.0)
    wide = np.array((0.055, 0.108, 0.172, 0.222, 0.255, 0.272, 0.258, 0.215, 0.175, 0.128, 0.07))
    mid = low + 0.50 * (top - low)
    a.torso = (x, top, low)
    a.body("torso", np.stack([x, mid, 0 * x], 1), np.stack([top - mid, mid - low, wide], 1), power=(2.1,) * 11, cap=0.5, n=61)
    f, h = STANCE.get(stance, (0,) * 4)[:2], STANCE.get(stance, (0,) * 4)[2:]
    for k, side in enumerate((-1, 1)):
        name = "lr"[k]
        if stance == "lie":
            folded(a, k, name, side, 1.0, ([(0.12, 0.14, 0.08), (0.10, 0.11, 0.075), (0.065, 0.065, 0.055), (0.050, 0.050, 0.045), (0.036, 0.036, 0.032), (0.040, 0.040, 0.034), (0.040, 0.040, 0.034)],
                                           [(0.20, 0.22, 0.10), (0.21, 0.20, 0.11), (0.14, 0.14, 0.10), (0.105, 0.10, 0.075), (0.072, 0.072, 0.055), (0.054, 0.054, 0.045), (0.038, 0.038, 0.034), (0.042, 0.042, 0.036), (0.042, 0.042, 0.036)]))
            continue
        j = leg([(0.48, 0.96, 0.085), (0.400, 0.785, 0.130), (0.395, 0.60, 0.130), (0.410, 0.415, 0.122), (0.405, 0.27, 0.118), (0.400, 0.125, 0.115), (0.425, 0.030, 0.115)], f[k], np.interp((0, 1, 1.5, 2, 2.5, 3, 4), range(5), FORE))
        a.body("fore_" + name, j * (1, 1, side), [(0.13, 0.15, 0.080), (0.105, 0.120, 0.070), (0.070, 0.070, 0.050), (0.049, 0.046, 0.040), (0.034, 0.036, 0.028), (0.039, 0.042, 0.032), (0.046, 0.038, 0.037)], up=(1, 0.12, 0), melt=0.05, n=37, cap=0.5)
        j = leg([(-0.455, 1.02, 0.095), (-0.43, 0.86, 0.125), (-0.425, 0.74, 0.130), (-0.495, 0.62, 0.126), (-0.590, 0.535, 0.121), (-0.655, 0.470, 0.118), (-0.640, 0.31, 0.115), (-0.612, 0.135, 0.113), (-0.585, 0.030, 0.113)], h[k], np.interp((0, 0.6, 1, 1.4, 1.75, 2, 2.5, 3, 4), range(5), HIND))
        a.body("hind_" + name, j * (1, 1, side), [(0.20, 0.22, 0.105), (0.215, 0.230, 0.105), (0.185, 0.195, 0.090), (0.125, 0.130, 0.068), (0.072, 0.080, 0.050), (0.050, 0.060, 0.041), (0.036, 0.040, 0.030), (0.041, 0.044, 0.034), (0.047, 0.040, 0.038)], up=(1, 0.25, 0), melt=0.05, n=49, cap=0.5)
    thick = 1.22 if kind == "bull" else 1.0
    a.neck(np.array([(0.230, 0.275, 0.135), (0.195, 0.240, 0.125), (0.150, 0.200, 0.100), (0.125, 0.165, 0.082), (0.115, 0.140, 0.075)]) * (1, thick, thick), (0, 0.22, 0.5, 0.8, 1.0), melt=0.07)
    # The skull with its jaw and the muzzle.
    a.on_head("head", [(-0.045, -0.035, 0), (0.05, -0.020, 0), (0.15, -0.020, 0), (0.26, -0.035, 0), (0.36, -0.052, 0), (0.450, -0.065, 0)], [(0.080, 0.110, 0.072), (0.105, 0.135, 0.084), (0.100, 0.118, 0.086), (0.078, 0.082, 0.062), (0.060, 0.062, 0.050), (0.050, 0.050, 0.045)], melt=0.05, power=2.3, cap=0.8, n=31)
    a.ear((-0.005, 0.055, 0.060), (-0.30, 0.72, 0.62), (0.80, 0.10, 0.55), 0.215, 0.050)
    if kind == "bull":                                               # in July the antlers are all but grown, thick and blunt in their velvet: the beam and five tines
        for line, thick_ in (([(0.02, 0.06, 0.050), (-0.10, 0.18, 0.140), (-0.27, 0.36, 0.270), (-0.42, 0.56, 0.340), (-0.49, 0.76, 0.335), (-0.47, 0.92, 0.285)], (0.042, 0.039, 0.037, 0.035, 0.029, 0.018)),
                             ([(0.00, 0.085, 0.065), (0.11, 0.125, 0.100), (0.20, 0.215, 0.120), (0.225, 0.300, 0.115)], (0.029, 0.026, 0.022, 0.014)),
                             ([(-0.03, 0.115, 0.095), (0.07, 0.185, 0.150), (0.14, 0.290, 0.175), (0.155, 0.360, 0.170)], (0.027, 0.025, 0.021, 0.014)),
                             ([(-0.18, 0.265, 0.205), (-0.09, 0.355, 0.270), (-0.04, 0.465, 0.290)], (0.026, 0.023, 0.015)),
                             ([(-0.385, 0.500, 0.325), (-0.30, 0.640, 0.395), (-0.265, 0.800, 0.410)], (0.030, 0.026, 0.015)),
                             ([(-0.485, 0.760, 0.335), (-0.555, 0.850, 0.365), (-0.590, 0.930, 0.360)], (0.026, 0.022, 0.014))):
            a.horn(line, thick_, "antler", sides=7)
    elif kind == "spike":
        a.horn([(0.02, 0.06, 0.048), (-0.05, 0.19, 0.090), (-0.09, 0.33, 0.125), (-0.10, 0.44, 0.120)], (0.024, 0.021, 0.018, 0.012), "antler", sides=7)
    a.body("tail", [(-0.67, 1.05, 0), (-0.725, 0.99, 0.01 + tail * 0.5), (-0.745, 0.89, 0.01 + tail)], [(0.035, 0.03, 0.035), (0.030, 0.026, 0.032), (0.014, 0.014, 0.016)], up=(-1, 0, 0), melt=0.03, n=9)
    a.eye = (0.135, 0.030, 0.082)
    return a


def pronghorn(first, second, stance="square", kind="doe", tail=0.0, shape=(1, 1, 1, 1)):
    a = Animal(first, second, (0.235, 0.700, 0.0), 0.44, (-0.26, 0.27, 0.50, 0.88), shape, 0.462 if stance == "lie" else 0.0)
    x = np.array((-0.400, -0.385, -0.345, -0.245, -0.13, 0.0, 0.13, 0.24, 0.33, 0.41, 0.455))
    top = np.array((0.74, 0.785, 0.830, 0.884, 0.897, 0.886, 0.872, 0.862, 0.800, 0.700, 0.61))
    low = np.array((0.67, 0.61, 0.555, 0.520, 0.500, 0.482, 0.462, 0.447, 0.450, 0.478, 0.53))
    wide = np.array((0.045, 0.080, 0.112, 0.142, 0.158, 0.168, 0.160, 0.142, 0.118, 0.085, 0.045))
    mid = low + 0.50 * (top - low)
    a.torso = (x, top, low)
    a.body("torso", np.stack([x, mid, 0 * x], 1), np.stack([top - mid, mid - low, wide], 1), power=(2.1,) * 11, cap=0.5, n=61, melt=0.02)
    f, h = np.array(STANCE.get(stance, (0,) * 4)[:2]) * 0.62, np.array(STANCE.get(stance, (0,) * 4)[2:]) * 0.62
    for k, side in enumerate((-1, 1)):
        name = "lr"[k]
        if stance == "lie":
            folded(a, k, name, side, 0.60, ([(0.080, 0.090, 0.050), (0.062, 0.070, 0.045), (0.040, 0.040, 0.034), (0.030, 0.030, 0.028), (0.021, 0.021, 0.019), (0.025, 0.025, 0.021), (0.025, 0.025, 0.021)],
                                            [(0.125, 0.130, 0.065), (0.125, 0.120, 0.068), (0.085, 0.085, 0.060), (0.064, 0.062, 0.046), (0.045, 0.045, 0.034), (0.034, 0.034, 0.028), (0.024, 0.024, 0.021), (0.026, 0.026, 0.022), (0.026, 0.026, 0.022)]))
            continue
        j = leg([(0.300, 0.640, 0.055), (0.245, 0.515, 0.085), (0.250, 0.395, 0.084), (0.262, 0.280, 0.078), (0.262, 0.180, 0.075), (0.262, 0.080, 0.073), (0.280, 0.020, 0.073)], f[k], np.interp((0, 1, 1.5, 2, 2.5, 3, 4), range(5), FORE))
        a.body("fore_" + name, j * (1, 1, side), [(0.085, 0.095, 0.052), (0.066, 0.075, 0.045), (0.040, 0.041, 0.031), (0.028, 0.026, 0.024), (0.019, 0.021, 0.017), (0.024, 0.026, 0.021), (0.030, 0.024, 0.024)], up=(1, 0.12, 0), melt=0.03, n=37, cap=0.5)
        j = leg([(-0.265, 0.720, 0.062), (-0.255, 0.610, 0.080), (-0.255, 0.530, 0.084), (-0.305, 0.455, 0.082), (-0.365, 0.395, 0.079), (-0.408, 0.350, 0.077), (-0.400, 0.230, 0.075), (-0.385, 0.090, 0.073), (-0.365, 0.020, 0.073)], h[k], np.interp((0, 0.6, 1, 1.4, 1.75, 2, 2.5, 3, 4), range(5), HIND))
        a.body("hind_" + name, j * (1, 1, side), [(0.125, 0.130, 0.068), (0.130, 0.125, 0.068), (0.110, 0.110, 0.057), (0.072, 0.078, 0.043), (0.044, 0.050, 0.032), (0.032, 0.040, 0.027), (0.023, 0.026, 0.020), (0.026, 0.030, 0.023), (0.031, 0.026, 0.025)], up=(1, 0.25, 0), melt=0.03, n=49, cap=0.5)
    thick = 1.18 if kind == "buck" else 1.0
    a.neck(np.array([(0.160, 0.175, 0.088), (0.120, 0.150, 0.080), (0.088, 0.112, 0.064), (0.078, 0.092, 0.055), (0.078, 0.086, 0.052)]) * (1, thick, thick), (0, 0.22, 0.5, 0.8, 1.0), melt=0.045)
    a.on_head("head", [(-0.030, -0.018, 0), (0.030, -0.008, 0), (0.090, -0.006, 0), (0.155, -0.020, 0), (0.215, -0.034, 0), (0.270, -0.046, 0)], [(0.058, 0.070, 0.048), (0.078, 0.088, 0.058), (0.076, 0.082, 0.062), (0.052, 0.060, 0.044), (0.037, 0.040, 0.033), (0.030, 0.031, 0.028)], melt=0.03, power=2.2, cap=0.8, n=31)
    a.ear((0.000, 0.045, 0.045), (-0.18, 0.86, 0.40), (0.72, 0.10, 0.65), 0.150, 0.034, thick=0.004)
    if kind == "buck":
        a.horn([(0.060, 0.055, 0.042), (0.034, 0.130, 0.070), (0.002, 0.210, 0.110), (-0.026, 0.272, 0.128), (-0.064, 0.308, 0.108), (-0.088, 0.296, 0.080)], (0.034, 0.033, 0.026, 0.018, 0.012, 0.005), flat=0.6, up=(1, 0, 0), sides=8)
        a.horn([(0.012, 0.155, 0.084), (0.055, 0.182, 0.100), (0.085, 0.212, 0.106)], (0.024, 0.018, 0.007), flat=0.5, up=(0, 1, 0), sides=6)
    elif kind == "doe":
        a.horn([(0.062, 0.060, 0.038), (0.048, 0.110, 0.046), (0.030, 0.140, 0.050)], (0.011, 0.008, 0.003), sides=6)
    a.body("tail", [(-0.375, 0.780, 0), (-0.410, 0.738, tail * 0.5), (-0.418, 0.680, tail)], [(0.024, 0.024, 0.030), (0.020, 0.018, 0.028), (0.010, 0.010, 0.014)], up=(-1, 0, 0), melt=0.02, n=9)
    a.eye = (0.092, 0.030, 0.058)
    return a


def bison(first, second, stance="square", kind="bull", tail=0.0, shape=(1, 1, 1, 1)):
    """tail: how far the tuft swings aside."""
    bull, calf = kind == "bull", kind == "calf"
    a = Animal(first, second, (0.45, 1.15, 0.0), 0.73 if bull else 0.66, (-0.95, 0.35, 0.72, 1.75), shape, 0.585 if stance == "lie" else 0.0)
    x = np.array((-1.345, -1.29, -1.15, -0.90, -0.52, -0.15, 0.15, 0.40, 0.60, 0.76, 0.87))
    top = np.array((1.17, 1.34, 1.475, 1.595, 1.680, 1.752, 1.795, 1.795, 1.715, 1.520, 1.28))
    low = np.array((1.03, 0.91, 0.82, 0.755, 0.665, 0.635, 0.600, 0.555, 0.530, 0.560, 0.68))
    if not bull:
        top = np.array((1.17, 1.34, 1.475, 1.570, 1.625, 1.668, 1.692, 1.682, 1.600, 1.430, 1.22))
        low = low + np.array((0, 0, 0, -0.02, -0.02, 0.0, 0.03, 0.06, 0.08, 0.08, 0.04))
    if calf:                                                         # no hump yet, the back level
        top = np.array((1.17, 1.33, 1.450, 1.525, 1.530, 1.540, 1.555, 1.545, 1.460, 1.300, 1.12))
    wide = np.array((0.08, 0.16, 0.255, 0.315, 0.370, 0.395, 0.395, 0.375, 0.320, 0.250, 0.15)) * (1.0 if bull else 0.98)
    mid = low + 0.44 * (top - low)
    a.torso = (x, top, low)
    a.body("torso", np.stack([x, mid, 0 * x], 1), np.stack([top - mid, mid - low, wide], 1), power=(2.1, 2.1, 2.1, 2.1, 2.05, 1.9, 1.75, 1.7, 1.7, 1.75, 1.9), cap=0.5, n=71, melt=0.03)
    f, h = np.array(STANCE.get(stance, (0,) * 4)[:2]) * 1.05, np.array(STANCE.get(stance, (0,) * 4)[2:]) * 1.05
    chaps = 1.0 if bull else 0.72
    for k, side in enumerate((-1, 1)):
        name = "lr"[k]
        if stance == "lie":
            folded(a, k, name, side, 1.55, ([(0.20, 0.22, 0.15), (0.16, 0.16, 0.13), (0.125, 0.125, 0.11), (0.095, 0.095, 0.085), (0.070, 0.070, 0.062), (0.070, 0.070, 0.060), (0.070, 0.070, 0.060)],
                                            [(0.27, 0.27, 0.15), (0.28, 0.27, 0.16), (0.21, 0.21, 0.15), (0.15, 0.15, 0.12), (0.11, 0.11, 0.09), (0.085, 0.085, 0.072), (0.060, 0.060, 0.052), (0.066, 0.066, 0.057), (0.066, 0.066, 0.057)]))
            continue
        j = leg([(0.40, 0.95, 0.150), (0.24, 0.72, 0.205), (0.23, 0.53, 0.200), (0.25, 0.36, 0.185), (0.25, 0.23, 0.180), (0.245, 0.105, 0.177), (0.28, 0.030, 0.177)], f[k], np.interp((0, 1, 1.5, 2, 2.5, 3, 4), range(5), FORE))
        a.body("fore_" + name, j * (1, 1, side), [(0.22, 0.24, 0.150), (0.155, 0.150, 0.110), (0.105, 0.105, 0.082), (0.075, 0.072, 0.062), (0.055, 0.057, 0.048), (0.063, 0.066, 0.055), (0.075, 0.062, 0.062)], up=(1, 0.10, 0), melt=0.08, n=37, cap=0.5)
        # The long hair on the forelegs, down to over the fetlock behind.
        c = np.stack([j[1] + (-0.03, -0.02, 0), j[2] + (-0.05, 0, 0), j[3] + (-0.07, 0.03, 0), j[4] + (-0.06, 0.07, 0)])
        if not calf:
            a.body("chaps_" + name, c * (1, 1, side), np.array([(0.18, 0.18, 0.125), (0.17, 0.18, 0.125), (0.125, 0.150, 0.105), (0.060, 0.080, 0.065)]) * (chaps, chaps, 0.6 + 0.4 * chaps), up=(1, 0.10, 0), melt=0.05, n=19, cap=0.9)
        j = leg([(-0.97, 1.15, 0.150), (-0.98, 0.95, 0.190), (-0.97, 0.80, 0.200), (-1.045, 0.665, 0.198), (-1.13, 0.575, 0.194), (-1.185, 0.500, 0.190), (-1.165, 0.330, 0.184), (-1.135, 0.125, 0.180), (-1.105, 0.030, 0.180)], h[k], np.interp((0, 0.6, 1, 1.4, 1.75, 2, 2.5, 3, 4), range(5), HIND))
        a.body("hind_" + name, j * (1, 1, side), [(0.28, 0.27, 0.150), (0.29, 0.29, 0.150), (0.25, 0.255, 0.125), (0.170, 0.175, 0.098), (0.108, 0.115, 0.078), (0.075, 0.090, 0.062), (0.055, 0.060, 0.049), (0.062, 0.067, 0.055), (0.074, 0.062, 0.062)], up=(1, 0.22, 0), melt=0.07, n=49, cap=0.5)
    n = np.array([(0.55, 0.54, 0.30), (0.45, 0.56, 0.29), (0.355, 0.58, 0.27), (0.29, 0.52, 0.25), (0.24, 0.40, 0.235)])
    a.neck(n if bull else n * (0.88, 0.82, 0.86) if not calf else n * (0.60, 0.58, 0.62), (0, 0.22, 0.5, 0.8, 1.0), melt=0.10, power=1.9)
    q = 1.0 if bull else 0.84
    along = np.array((-0.10, 0.03, 0.18, 0.33, 0.46, 0.56, 0.655)) * q
    lift = np.array((-0.02, 0.0, 0.0, -0.01, -0.03, -0.055, -0.07)) * q
    size = np.array([(0.22, 0.24, 0.20), (0.325, 0.29, 0.265), (0.335, 0.30, 0.275), (0.295, 0.28, 0.235), (0.215, 0.235, 0.175), (0.130, 0.165, 0.130), (0.085, 0.100, 0.105)])
    if not bull:                                                     # a cow's head is slim and her crown low
        size = np.array([(0.14, 0.20, 0.155), (0.205, 0.225, 0.185), (0.205, 0.235, 0.185), (0.165, 0.215, 0.155), (0.130, 0.175, 0.125), (0.098, 0.125, 0.100), (0.072, 0.080, 0.085)])
    a.on_head("head", np.stack([along, lift, 0 * along], 1), size, melt=0.06, power=2.1, cap=0.6, n=37)
    b = 1.0 if bull else 0.60
    if not calf:
        a.on_head("beard", np.array([(0.40, -0.17, 0), (0.55, -0.29, 0), (0.69, -0.39, 0), (0.70 + 0.14 * b, -0.40 - 0.09 * b, 0)]) * (q, q * (0.55 + 0.45 * b), 1), np.array([(0.15, 0.15, 0.10), (0.125, 0.125, 0.080), (0.080, 0.080, 0.055), (0.024, 0.024, 0.018)]) * b, up=(1, 0.4, 0), melt=0.05, n=13)
    if calf:
        pass
    elif bull:
        a.horn([(0.19, 0.00, 0.20), (0.190, 0.005, 0.315), (0.145, 0.040, 0.395), (0.060, 0.110, 0.410), (-0.020, 0.170, 0.365)], (0.062, 0.056, 0.044, 0.028, 0.007), sides=9)
    else:
        a.horn([(0.14, 0.03, 0.14), (0.135, 0.040, 0.235), (0.095, 0.080, 0.295), (0.030, 0.150, 0.300), (-0.035, 0.205, 0.255)], (0.040, 0.035, 0.028, 0.018, 0.005), sides=8)
    a.ear((0.09, 0.02, 0.215) if bull else (0.07, 0.02, 0.140), (-0.25, -0.10, 0.95), (0.75, 0.3, 0.1), 0.17 if not calf else 0.24, 0.045 if not calf else 0.065)
    a.body("tail", [(-1.27, 1.44, 0), (-1.375, 1.40, 0.01 + tail * 0.1), (-1.420, 1.24, 0.01 + tail * 0.4), (-1.405, 1.05, 0.01 + tail * 0.8), (-1.385, 0.86, 0.01 + tail), (-1.375, 0.74, 0.01 + tail * 1.1)], [(0.045, 0.045, 0.045), (0.032, 0.032, 0.030), (0.022, 0.022, 0.022), (0.022, 0.022, 0.022), (0.042, 0.040, 0.040), (0.012, 0.012, 0.012)], up=(-1, 0, 0), melt=0.03, n=26)
    a.eye = (0.27 * q, 0.03, 0.215 * q)
    return a


# ---------------------------------------------------------------- coats
def noise(p, size, seed=0):
    """A smooth value between -1 and 1 at points, lumps about size metres wide (size may differ along the axes)."""
    q = p / np.asarray(size, float) + (17.3 * seed, 9.1 * seed, 3.7 * seed)
    i = np.floor(q).astype(np.int64)
    f = q - i
    f = f * f * (3 - 2 * f)
    out = np.zeros(len(p))
    for a in (0, 1):
        for b in (0, 1):
            for c in (0, 1):
                h = (i[:, 0] + a) * 73856093 ^ (i[:, 1] + b) * 19349663 ^ (i[:, 2] + c) * 83492791 ^ (seed * 7919 + 13)
                h = (h ^ (h >> 13)) * 1274126177 & 0xFFFFFFFF
                v = ((h ^ (h >> 16)) & 0xFFFF) / 32767.5 - 1
                out += v * np.where(a, f[:, 0], 1 - f[:, 0]) * np.where(b, f[:, 1], 1 - f[:, 1]) * np.where(c, f[:, 2], 1 - f[:, 2])
    return out


class Place:
    """Where on the animal the points of its skin lie (in the attitude it is made in): p; of(names) their share in some of the parts; at(part) the station along it; s, over: along and above the neck's line; h: in the
    head's own frame (along, up, aside); n: the skin's direction."""

    def __init__(self, a, p, n, w, q):
        self.a, self.p, self.n, self.w, self.q = a, a.grown(p), n, w, q
        self.groups = np.array([t.group for t in a.tubes])
        o, f = a.head()
        self.h = (p - o) @ f / a.shape[3]
        c, t, u, side = neck_line(a.base, a.length * a.middle.long, a.middle.pitch, a.middle.yaw)
        i = list(self.groups).index("neck")
        k = q[:, i] / (len(c) - 1)
        self.s = np.clip(k, 0, 1)
        m = np.linspace(0, 1, len(c))
        d = p - np.stack([np.interp(self.s, m, c[:, j]) for j in range(3)], 1)
        self.over = (d * np.stack([np.interp(self.s, m, u[:, j]) for j in range(3)], 1)).sum(1) / np.interp(self.s, (0, 1), (a.shape[1], a.shape[3]))
        p = self.p
        x, top, low = a.torso
        self.top, self.low = np.interp(p[:, 0], x, top), np.interp(p[:, 0], x, low)
        self.high = (p[:, 1] - self.low) / np.maximum(self.top - self.low, 1e-3)       # 0 the belly's line, 1 the back's

    def of(self, *names):
        return self.w[:, np.isin(self.groups, names)].sum(1)

    def legs(self, *names):
        """Share in legs whose name starts so, and the station along the nearest of them."""
        on = np.array([any(g.startswith(n) for n in names) for g in self.groups])
        w = self.w[:, on]
        return w.sum(1), np.take_along_axis(self.q[:, on], w.argmax(1)[:, None], 1)[:, 0]


def over(c, colour, w):
    """Colour laid over colours by a weight."""
    w = np.clip(np.asarray(w, float), 0, 1)[:, None]
    return c * (1 - w) + np.asarray(colour, float) * w


def spot(h, at, radius):
    """1 in a round spot on either side of the head, soft at its rim."""
    d = np.linalg.norm((h - at) * (1, 1, 1), axis=1)
    e = np.linalg.norm((h - np.asarray(at) * (1, 1, -1)), axis=1)
    return 1 - smooth(radius * 0.75, radius * 1.25, np.minimum(d, e))


def elk_coat(k, kind="cow"):
    """July: short and tan, neck, head and legs dark brown, a pale rump with a dark rim; calves still spotted. Nothing of it is red: (170, 140, 105) is what a flank in the sun shows."""
    p, h, n = k.p, k.h, k.n
    c = np.tile(np.array((0.152, 0.098, 0.050)), (len(p), 1))
    c = over(c, (0.117, 0.074, 0.038), 0.55 * smooth(0.72, 1.0, k.high))                          # the back a little deeper
    c = over(c, (0.185, 0.124, 0.068), 0.45 * smooth(0.30, 0.55, k.high) * (1 - smooth(0.62, 0.85, k.high)))
    c = over(c, (0.053, 0.035, 0.023), 0.85 * (1 - smooth(-0.02, 0.17, k.high)) * k.of("torso"))  # the belly dark
    edge = p[:, 0] + 0.610 - 0.13 * smooth(0.80, 1.22, p[:, 1])
    rump = smooth(0.035, -0.035, edge) * smooth(0.62, 0.78, p[:, 1])
    rim = smooth(0.14, 0.04, edge) * smooth(0.54, 0.68, p[:, 1]) * (1 - smooth(0.92, 1.14, p[:, 1]))
    c = over(c, (0.034, 0.023, 0.016), 0.75 * rim)
    c = over(c, (0.265, 0.196, 0.116), rump)
    c = over(c, (0.237, 0.163, 0.092), k.of("tail"))
    dark = (0.037, 0.024, 0.016) if kind != "calf" else (0.068, 0.044, 0.027)
    w, at = k.legs("fore")
    c = over(c, dark, 0.92 * w * smooth(0.75, 1.75, at))
    c = over(c, (0.111, 0.073, 0.044), 0.55 * w * smooth(1.6, 2.4, at) * smooth(0.25, 0.7, n[:, 0]))  # the shins lighter in front
    w, at = k.legs("hind")
    c = over(c, dark, 0.92 * w * smooth(2.0, 3.6, at))
    c = over(c, (0.126, 0.083, 0.050), 0.55 * w * smooth(4.2, 5.2, at) * smooth(-0.25, -0.7, n[:, 0]))
    neck = np.clip(k.of("neck", "head"), 0, 1) * smooth(0.10, 0.42, k.s)
    c = over(c, (0.031, 0.021, 0.014), 0.95 * neck)
    c = over(c, (0.055, 0.036, 0.023), 0.6 * neck * smooth(0.02, 0.12, k.over) * (1 - smooth(0.9, 1.0, k.s)))   # the nape lighter than the throat
    head = k.of("head") * smooth(-0.02, 0.06, h[:, 0])
    c = over(c, (0.050, 0.033, 0.023), head)
    c = over(c, (0.078, 0.053, 0.037), 0.7 * head * smooth(0.10, 0.2, h[:, 0]) * (1 - smooth(0.0, 0.07, np.abs(h[:, 1] + 0.03))))
    c = over(c, (0.022, 0.016, 0.013), head * smooth(0.425, 0.465, h[:, 0]))
    c = over(c, (0.192, 0.152, 0.115), 0.8 * head * smooth(0.34, 0.40, h[:, 0]) * (1 - smooth(0.42, 0.45, h[:, 0])) * smooth(-0.075, -0.10, h[:, 1]))
    c = over(c, (0.006, 0.004, 0.004), head * spot(h, k.a.eye, 0.020))
    if kind == "calf":
        r = np.sin(p[:, 0] * 2 * np.pi / 0.115 + 1.7 * np.round(p[:, 1] / 0.062)) * np.cos(p[:, 1] * 2 * np.pi / 0.062)
        c = over(c, (0.266, 0.204, 0.133), 0.60 * smooth(0.52, 0.82, r) * smooth(0.35, 0.5, k.high) * k.of("torso", "hind_l", "hind_r", "fore_l", "fore_r") * (p[:, 1] > 0.72))
    c = over(c, (0.009, 0.007, 0.007), (1 - smooth(0.030, 0.055, p[:, 1])) * k.legs("fore", "hind")[0])
    return c * (1 + 0.12 * noise(p, (0.30, 0.22, 0.22), 1) + 0.13 * noise(p, (0.120, 0.060, 0.060), 3) + 0.13 * noise(p, (0.055, 0.028, 0.028), 2))[:, None]


def pronghorn_coat(k, kind="doe"):
    p, h, n = k.p, k.h, k.n
    tan, white, black, cream = (0.205, 0.122, 0.056), (0.388, 0.353, 0.296), (0.021, 0.014, 0.011), (0.304, 0.239, 0.167)
    c = np.tile(np.array(tan), (len(p), 1))
    c = over(c, (0.152, 0.089, 0.041), 0.5 * smooth(0.80, 1.0, k.high))
    # The white of the flank: up to under half the body's height between haunch and shoulder; all of the belly.
    x, y = p[:, 0], p[:, 1]
    flank = smooth(-0.155, -0.125, x - 0.20 * (0.70 - y)) * smooth(0.235, 0.205, x + 0.20 * (y - 0.62)) * smooth(0.708, 0.690, y - 0.03 * x)
    c = over(c, white, flank * k.of("torso"))
    c = over(c, white, k.of("torso", "fore_l", "fore_r", "neck") * smooth(0.545, 0.500, y + 0.10 * np.clip(x - 0.2, 0, 1)) * (x > -0.3))
    c = over(c, white, smooth(0.015, -0.015, x + 0.335 - 0.10 * smooth(0.62, 0.88, y)) * smooth(0.585, 0.64, y))    # the rump
    c = over(c, (0.236, 0.152, 0.082), 0.35 * k.of("tail"))
    # The legs tan outside, white inside.
    w, at = k.legs("fore")
    out = np.sign(p[:, 2]) * n[:, 2]
    c = over(c, (0.236, 0.152, 0.082), w * smooth(0.9, 1.8, at))
    c = over(c, cream, 0.85 * w * smooth(0.5, 1.4, at) * smooth(0.15, -0.35, out))
    w, at = k.legs("hind")
    c = over(c, (0.236, 0.152, 0.082), w * smooth(2.2, 4.0, at))
    c = over(c, cream, 0.85 * w * smooth(1.6, 3.0, at) * smooth(0.15, -0.35, out))
    # The throat's two white bands and the white of the breast; a dark mane on the nape.
    neck, under = np.clip(k.of("neck", "head"), 0, 1), -k.over
    side = np.abs(p[:, 2])
    front = smooth(0.012, 0.045, under - 0.25 * side)
    c = over(c, white, neck * front * smooth(0.36, 0.27, k.s + 0.6 * (0.10 - under)) * smooth(0.02, 0.10, k.s))
    c = over(c, white, neck * front * smooth(0.050, 0.030, np.abs(k.s - 0.52 - 0.5 * (under - 0.09))))
    c = over(c, white, neck * front * smooth(0.048, 0.028, np.abs(k.s - 0.76 - 0.5 * (under - 0.08))))
    c = over(c, (0.080, 0.047, 0.026), 0.7 * neck * smooth(0.045, 0.085, k.over) * smooth(0.25, 0.45, k.s))
    head = k.of("head") * smooth(-0.015, 0.03, h[:, 0])
    c = over(c, tan, head)
    c = over(c, white, head * smooth(0.0, -0.022, h[:, 1] + 0.10 * (h[:, 0] - 0.10)) * smooth(0.0, 0.05, h[:, 0]))      # cheek and jaw
    c = over(c, white, 0.8 * head * smooth(0.050, 0.070, h[:, 1]) * smooth(0.055, 0.02, h[:, 0]))                       # between the ears
    if kind == "buck":
        c = over(c, black, 0.92 * head * smooth(0.070, 0.105, h[:, 0]) * smooth(-0.012, 0.012, h[:, 1] + 0.18 * (h[:, 0] - 0.10)))   # the mask down the nose
        c = over(c, black, 0.95 * np.clip(neck + head, 0, 1) * smooth(0.050, 0.030, np.linalg.norm((np.abs(h) - (0.0, 0.0, 0.0)) * (1, 1, 0) - (0.018, 0.055, 0), axis=1)) * (h[:, 1] < 0))
    c = over(c, black, head * smooth(0.238, 0.262, h[:, 0]))
    c = over(c, (0.005, 0.004, 0.003), head * spot(h, k.a.eye, 0.018))
    c = over(c, (0.009, 0.008, 0.007), (1 - smooth(0.022, 0.038, y)) * k.legs("fore", "hind")[0])
    return c * (1 + 0.10 * noise(p, (0.20, 0.15, 0.15), 1) + 0.11 * noise(p, (0.080, 0.040, 0.040), 3) + 0.12 * noise(p, (0.040, 0.020, 0.020), 2))[:, None]


def bison_coat(k, kind="bull"):
    p, h, n = k.p, k.h, k.n
    x, y = p[:, 0], p[:, 1]
    if kind == "calf":
        c = np.tile(np.array((0.070, 0.034, 0.017)), (len(p), 1))
        c = over(c, (0.089, 0.048, 0.025), 0.5 * (1 - smooth(0.0, 0.35, k.high)))
        c = over(c, (0.049, 0.024, 0.013), 0.55 * smooth(0.85, 1.0, k.high))
        c = over(c, (0.044, 0.023, 0.013), 0.6 * k.of("head") * smooth(0.30, 0.5, h[:, 0]))
        c = over(c, (0.014, 0.010, 0.009), k.of("head") * smooth(0.60, 0.64, h[:, 0]))
        c = over(c, (0.005, 0.004, 0.003), k.of("head") * spot(h, k.a.eye, 0.040))
    else:
        rear, cape, dark = (0.032, 0.020, 0.013), (0.055, 0.032, 0.017), (0.013, 0.009, 0.007)
        c = np.tile(np.array(rear), (len(p), 1))
        c = over(c, (0.025, 0.017, 0.012), 0.8 * (1 - smooth(0.05, 0.40, k.high)))
        front = smooth(-0.26, 0.14, x + 0.16 * noise(p, (0.35, 0.30, 0.30), 4) - 0.75 * np.clip(y - 1.45, 0, 1))      # the cape runs back along the spine
        c = over(c, cape, front)
        c = over(c, (0.030, 0.017, 0.010), front * (1 - smooth(0.72, 1.12, y + 0.06 * noise(p, (0.25, 0.2, 0.2), 5))))
        w, at = k.legs("fore", "chaps")
        c = over(c, dark, w * (1 - smooth(0.62, 0.86, y)))
        w, at = k.legs("hind")
        c = over(c, (0.021, 0.014, 0.010), 0.8 * w * smooth(2.0, 3.6, at))
        neck = np.clip(k.of("neck", "head", "beard"), 0, 1)
        c = over(c, dark, neck * smooth(0.62, 0.95, k.s))
        c = over(c, dark, neck * smooth(0.0, 0.25, -k.over) * smooth(0.15, 0.6, k.s))
        c = over(c, dark, k.of("head", "beard"))
        c = over(c, (0.034, 0.020, 0.012) if kind != "bull" else (0.022, 0.014, 0.010), 0.6 * k.of("head") * smooth(0.0, 0.6, n[:, 1]))
        c = over(c, (0.010, 0.008, 0.007), k.of("head") * smooth(0.60, 0.66, h[:, 0]))
        c = over(c, dark, k.of("tail") * smooth(3.0, 3.8, k.legs("tail")[1]))
        c = over(c, (0.004, 0.004, 0.004), k.of("head") * spot(h, k.a.eye, 0.022))
    c = over(c, (0.012, 0.010, 0.009), (1 - smooth(0.045, 0.075, y)) * k.legs("fore", "hind")[0])
    return c * (1 + 0.13 * noise(p, (0.22, 0.30, 0.22), 1) + 0.16 * noise(p, (0.05, 0.09, 0.05), 2))[:, None]


# What sticks in the skin: (outside or all of it, the hollow of an ear, the tip of a horn).
LOOSE = {"elk": ((0.065, 0.043, 0.028), (0.148, 0.111, 0.080), (0.078, 0.055, 0.037)), "pronghorn": ((0.198, 0.122, 0.062), (0.319, 0.277, 0.224), (0.017, 0.014, 0.012)), "bison": ((0.018, 0.012, 0.009), (0.034, 0.022, 0.015), (0.044, 0.039, 0.034)),
         "bison_calf": ((0.061, 0.030, 0.015), (0.056, 0.031, 0.017), (0.037, 0.033, 0.029))}


def turned(pitch, head, turn=0.0, sink=0.0, roll=0.0, long=1.0):
    """An attitude whose head looks to the right by turn degrees; the neck takes a good half of it."""
    return Attitude(pitch, np.array((0, 0.12, 0.38, 0.55)) * turn, (head, turn, roll), sink, long)


LOOK = {"up": turned((8, 25, 58, 63), -19), "up_left": turned((8, 26, 57, 61), -17, -70), "up_right": turned((8, 26, 57, 61), -17, 70),
        "down": turned((-6, -36, -47, -44), -86, 0, 0.13), "down_left": turned((-6, -36, -45, -42), -83, -42, 0.13), "down_right": turned((-6, -36, -45, -42), -83, 42, 0.13),
        "level": turned((6, 18, 34, 38), -26), "rest": turned((10, 34, 62, 66), -18, 25), "rest_left": turned((10, 34, 60, 64), -16, -60),
        "lick": Attitude((8, 14, 6, -8), (0, 28, 84, 122), (-34, 160, 10))}
LOOK_P = {"up": turned((10, 32, 62, 68), -20), "up_left": turned((10, 32, 61, 66), -18, -72), "up_right": turned((10, 32, 61, 66), -18, 72), "browse": turned((0, -8, -18, -18), -52, 18, 0.03),
          "down": turned((-10, -42, -62, -60), -84, 0, 0.09), "down_left": turned((-10, -42, -60, -58), -82, -40, 0.09), "walk": turned((2, 14, 32, 38), -26), "rest": turned((10, 34, 62, 68), -20, 30),
          "rest_left": turned((10, 34, 62, 68), -18, -65)}
LOOK_B = {"up": turned((0, 16, 28, 28), -46), "up_left": turned((0, 14, 26, 26), -48, -48), "up_right": turned((0, 14, 26, 26), -48, 48), "carry": turned((0, 10, 20, 20), -58), "low": turned((-2, 0, 4, 4), -64, long=0.95),
          "down": turned((-12, -38, -46, -42), -85, 0, 0.05, long=0.86), "down_left": turned((-12, -37, -44, -40), -83, -30, 0.05, long=0.86),
          "calf": turned((0, 10, 18, 18), -34), "calf_left": turned((0, 12, 20, 20), -32, -65), "calf_down": turned((-10, -40, -54, -52), -84, 0, 0.10)}
