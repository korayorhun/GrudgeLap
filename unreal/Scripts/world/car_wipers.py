"""The windscreens' real wipers (0.93): a pair a car, nodes Wiper_L and Wiper_R, which the game turns as it turns the needles (cars.py, WIPERS), in place of the ones that lay parked in the models.

blender --background --factory-startup --python car_wipers.py -- <key ...> [to=<folder>]        (without keys: all of CARS)

writes Import/Cars/wipers/<key>.glb and .json ("drop": what leaves the old model), which cars_join.py hangs on the car, and prints the rows for cars.py (WIPERS: how far each turns) and for
GlpWindscreen.cpp (Blades: the fans the windscreen's shader clears of drops). Those have to agree with the blades to a hand's width at the most, so they are not chosen but measured here:
where the driver sees each blade pass, on the plane the shader draws in.

A wiper is stiff and turns about one axis, a windscreen is curved: the axis is the one that keeps the blade nearest to the glass over the whole sweep, and the blade is bent to the mean of what
it meets. Places are the plan's (x to the car's right, y ahead, metres), angles the blade's direction in degrees from the car's right, upwards."""
import json
import math
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from cabin_lib import *  # noqa: E402,F403

IMPORT = os.path.join(os.path.dirname(os.path.dirname(HERE)), "Import")
OUT = os.path.join(IMPORT, "Cars", "wipers")
RISE = 0.5                                      # the shader's plane rises so from the bonnet's line, radians (AGlpGame::SyncWindscreen)

# pivot: the spindle's place on the scuttle; inner, reach: where the blade begins and ends, from the spindle; off: how far the blade's line passes the spindle (more than nothing: ahead of it on
# the way up); rest, top: the blade's direction parked and at the turn; knee: where the arm bends (along the blade, ahead of it), when it must pass round the other one's tip.
# kind: "yoke", a blade held by a yoke with two small ones; "flat", a spring blade under a rubber spoiler. glass: the part of the glass that is the windscreen (y from, to). drop: the model's own.
CARS = {
    "v8": dict(kind="flat", glass=(0.30, 1.50), drop=[dict(node="^Object_(161|163|165|167)$")],
               L=dict(pivot=(-0.460, 1.385), inner=0.270, reach=0.862, off=0.020, rest=7.0, top=96.0), R=dict(pivot=(-0.040, 1.480), inner=0.440, reach=0.760, off=-0.100, rest=31.0, top=106.0, knee=(0.26, -0.115))),
    "458": dict(kind="flat", glass=(0.30, 1.50), lip="^Shell$", drop=[dict(node="^Wiper_[LR]$")],
                L=dict(pivot=(-0.638, 1.167), inner=0.200, reach=0.735, off=0.020, rest=-10.0, top=82.0), R=dict(pivot=(-0.060, 1.388), inner=0.264, reach=0.800, off=-0.060, rest=28.0, top=104.0, knee=(0.27, -0.085))),
    "hothatch": dict(kind="yoke", glass=(0.03, 0.615), drop=[],
                     L=dict(pivot=(-0.470, 0.545), inner=0.140, reach=0.570, off=0.030, rest=1.0, top=87.0), R=dict(pivot=(-0.030, 0.640), inner=0.190, reach=0.630, off=0.000, rest=17.0, top=101.0)),
    "five": dict(kind="yoke", glass=(-0.10, 0.70), drop=[dict(node="^Detail_detail 1_0$", whole=((-0.580, 0.480, 0.2580), (0.590, 0.625, 0.325)))],
                 L=dict(pivot=(-0.546, 0.563), inner=0.120, reach=0.585, off=0.060, rest=-5.0, top=77.0), R=dict(pivot=(-0.005, 0.606), inner=0.120, reach=0.590, off=0.050, rest=7.0, top=99.0)),
    "clio": dict(kind="yoke", glass=(-0.10, 0.90), drop=[dict(node="^Object_8$", whole=((-0.580, 0.640, 0.255), (0.580, 0.790, 0.356)))],
                 L=dict(pivot=(-0.555, 0.700), inner=0.130, reach=0.608, off=0.030, rest=-3.0, top=79.0), R=dict(pivot=(-0.093, 0.760), inner=0.146, reach=0.630, off=0.000, rest=10.0, top=98.0)),
    # Of these four only the fleet car has any in its model; the others were driven without.
    "turbohatch": dict(kind="yoke", glass=(0.00, 0.80), drop=[],
                       L=dict(pivot=(-0.560, 0.640), inner=0.130, reach=0.585, off=0.030, rest=-2.0, top=80.0), R=dict(pivot=(-0.030, 0.690), inner=0.130, reach=0.560, off=0.010, rest=9.0, top=98.0)),
    "estate": dict(kind="yoke", glass=(0.05, 0.60), drop=[],
                   L=dict(pivot=(-0.460, 0.535), inner=0.100, reach=0.470, off=0.020, rest=1.0, top=92.0), R=dict(pivot=(0.010, 0.545), inner=0.100, reach=0.470, off=0.020, rest=3.0, top=96.0)),
    "fleet": dict(kind="flat", glass=(-0.12, 0.70), drop=[dict(node="^mesh_Wipper")],
                  L=dict(pivot=(-0.560, 0.570), inner=0.140, reach=0.650, off=0.030, rest=-2.0, top=86.0), R=dict(pivot=(0.000, 0.620), inner=0.130, reach=0.560, off=0.010, rest=10.0, top=97.0)),
    "brz": dict(kind="flat", glass=(0.03, 0.95), drop=[],
                L=dict(pivot=(-0.520, 0.780), inner=0.130, reach=0.650, off=0.030, rest=2.0, top=90.0), R=dict(pivot=(-0.020, 0.860), inner=0.195, reach=0.645, off=-0.010, rest=23.0, top=99.0)),
}
S = np.linspace(0, 1, 41)                       # the blade from its inner end to its tip


# --- the glass ------------------------------------------------------------------------------------------------------------------------------------------------------------------
class Pane:
    """The windscreen's outside as a smooth surface z(x, y), which goes on past the pane's edges (a spindle stands on the scuttle)."""
    POWERS = [(i, j) for i in range(5) for j in range(4) if i + j <= 4 and not (j == 3 and i)]

    def __init__(self, tri, n=64):
        low, high = tri.reshape(-1, 3).min(0), tri.reshape(-1, 3).max(0)
        x, y = (g.ravel() for g in np.meshgrid(np.linspace(low[0], high[0], n)[1:-1], np.linspace(low[1], high[1], n)[1:-1]))
        z = np.full(len(x), -9.0)
        a, b, c = tri[:, 0], tri[:, 1], tri[:, 2]
        d = (b[:, 1] - c[:, 1]) * (a[:, 0] - c[:, 0]) + (c[:, 0] - b[:, 0]) * (a[:, 1] - c[:, 1])
        for p, q, r, whole in zip(a, b, c, d):
            if abs(whole) < 1e-12:
                continue
            u = ((q[1] - r[1]) * (x - r[0]) + (r[0] - q[0]) * (y - r[1])) / whole
            v = ((r[1] - p[1]) * (x - r[0]) + (p[0] - r[0]) * (y - r[1])) / whole
            k = (u >= -1e-6) & (v >= -1e-6) & (u + v <= 1 + 1e-6)
            z[k] = np.maximum(z[k], u[k] * p[2] + v[k] * q[2] + (1 - u[k] - v[k]) * r[2])
        k = z > -5
        self.middle = y[k].mean()
        for _ in range(8):                                                              # what is not the windscreen (a side window's foot, a rim) falls out of the fit
            self.k = np.linalg.lstsq(self._terms(x[k], y[k]), z[k], rcond=None)[0]
            miss = np.abs(z - self.z(x, y))
            k = (z > -5) & (miss < max(0.006, 3 * float(np.median(miss[k]))))
        self.miss, self.share, self.points = float(np.percentile(miss[k], 99)), k.sum() / (z > -5).sum(), np.stack([x[k], y[k]], 1)

    def _terms(self, x, y):
        return np.stack([np.asarray(x, float) ** i * (np.asarray(y, float) - self.middle) ** j for i, j in self.POWERS], -1)

    def z(self, x, y):
        return self._terms(x, y) @ self.k

    def margins(self, p):
        """How far places of the plan lie inside the pane's left and right edge (metres, below nothing: beyond it), None where the pane does not reach along the car."""
        out = []
        for x, y in np.asarray(p)[:, :2]:
            row = self.points[np.abs(self.points[:, 1] - y) < 0.012, 0]
            out.append((x - row.min(), row.max() - x) if len(row) else (np.nan, np.nan))
        return np.array(out)

    def hit(self, start, way, first):
        """How far along each line start + t way its place on the glass lies, from a first guess."""
        f = lambda t: start[..., 2] + t * way[..., 2] - self.z(start[..., 0] + t * way[..., 0], start[..., 1] + t * way[..., 1])
        a = np.asarray(first, float)
        b = a + 1e-3
        fa, fb = f(a), f(b)
        for _ in range(24):
            slope = np.where(np.abs(fb - fa) < 1e-14, 1e-14, fb - fa)
            a, fa, b = b, fb, b - np.clip(fb * (b - a) / slope, -0.2, 0.2)
            fb = f(b)
        return b


def windscreen(car, low, high):
    """The model's windscreen: glass before the driver that looks up."""
    tri = car._old[0][np.char.startswith(car._old[2].astype(str), "GLP_Glass")]
    n = unit(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]) + 1e-15)
    m = tri.mean(1)
    k = (np.abs(n[:, 2]) > 0.3) & (np.abs(n[:, 0]) < 0.6) & (np.abs(m[:, 0]) < 0.76) & (m[:, 1] > max(low, car.eye[1])) & (m[:, 1] < high) & (m[:, 2] > car.eye[2] - 0.45)
    return Pane(tri[k])


def seat(key, car):
    """The driver's eyes: the cabin's own when it moved them (parts/<key>.glb), else the model's."""
    from prepare_car_model import load, world_matrices
    path = os.path.join(IMPORT, "Cars", "parts", f"{key}.glb")
    if os.path.exists(path):
        doc, _ = load(path)
        worlds, _ = world_matrices(doc)
        for i, n in enumerate(doc["nodes"]):
            if n.get("name") == "Eye":
                return from_gltf(worlds[i][:3, 3])
    return car.eye


def cowl(car, eye):
    """The windscreen's lower edge on the car's middle line, whence the shader measures: the lowest glass a fan of looks from the eyes meets (prepare_model_car.py, Merger.cowl): (y, z)."""
    from mathutils import Vector
    lowest = None
    for yaw in np.radians(np.arange(-20.0, 20.1, 2.0)):
        for pitch in np.radians(np.arange(10.0, -40.1, -1.0)):
            hit = car.shell.ray(eye, (math.sin(yaw) * math.cos(pitch), math.cos(yaw) * math.cos(pitch), math.sin(pitch)), "glass", True)
            if hit is not None and hit[0] < 1.6 and (lowest is None or hit[1][2] < lowest[2]):
                lowest = hit[1]
    return lowest[1:]


# --- one wiper ------------------------------------------------------------------------------------------------------------------------------------------------------------------
class Wiper:
    def __init__(self, pane, pivot, inner, reach, off, rest, top, knee=None, stands=0.0, body=None):
        self.pane, self.off, self.rest, self.top, self.body = pane, off, rest, top, body
        self.foot = np.array([*pivot, float(pane.z(*pivot)) + stands])                  # stands: how far over the glass's own run the scuttle lies there
        self.ends = np.sqrt(inner ** 2 - off ** 2), np.sqrt(reach ** 2 - off ** 2)
        self.middle, self.knee = np.array([0.5 * (self.ends[0] + self.ends[1]), off]), knee
        blade = np.stack([self.ends[0] + S * (self.ends[1] - self.ends[0]), np.full(len(S), off)], 1)
        self._settle(blade)

    def at(self, axis, line, share):
        """Points of the wiper's plane (along the blade, ahead of it) at a share of the sweep: in the car, and the plane's own up."""
        f = frame(self.foot, axis, (0, -0.86, 0.51))
        b = math.radians(self.rest + (self.top - self.rest) * share)
        right, up = line[:, 0] * math.cos(b) - line[:, 1] * math.sin(b), line[:, 0] * math.sin(b) + line[:, 1] * math.cos(b)
        return self.foot - right[:, None] * f[:3, 0] + up[:, None] * f[:3, 1], f[:3, 2]

    def glass(self, axis, line, share):
        """How high the glass stands over the wiper's plane there."""
        start, up = self.at(axis, line, share)
        return self.pane.hit(start, np.broadcast_to(up, start.shape), np.zeros(len(start)))

    def _settle(self, blade):
        shares = np.linspace(0, 1, 9)
        weigh = np.where(shares < 0.01, 3.0, 1.0)[:, None]                              # parked it is seen from near, in the showroom
        def lie(heights):
            z = 0.45 * heights[0] + 0.275 * (heights.min(0) + heights.max(0))
            return np.polyval(np.polyfit(S[::4], z, 3), S[::4])
        def off(v):
            h = np.stack([self.glass((v[0], v[1], 1.0), blade[::4], q) for q in shares])
            d = (h - lie(h)) * weigh
            return np.abs(d).max() + 0.2 * np.sqrt((d ** 2).mean())
        v, step = np.array([-0.2 * self.foot[0] * -1.0, 0.75]), 0.16
        best = off(v)
        while step > 0.0006:
            for way in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, -1), (1, -1), (-1, 1)):
                c = off(v + np.array(way) * step)
                if c < best - 1e-8:
                    v, best = v + np.array(way) * step, c
                    break
            else:
                step *= 0.5
        self.axis = unit((v[0], v[1], 1.0))
        self.blade = blade
        h = np.stack([self.glass(self.axis, blade, q) for q in np.linspace(0, 1, 21)])
        self.z = np.polyval(np.polyfit(S, 0.45 * h[0] + 0.275 * (h.min(0) + h.max(0)), 3), S)
        self.away = self.z - h                                                          # metres off the glass, below nothing: into it

    def place(self, share, out=0.0):
        """The blade's points (its foot on the glass) in the car at a share of the sweep."""
        p, up = self.at(self.axis, self.blade, share)
        return p + (self.z + out)[:, None] * up

    def arm(self, over=0.030, clear=0.017):
        """The arm's way: from the spindle (over the knee) to `over` above the blade's middle, nowhere nearer than `clear` to the glass in all of the sweep: (n, 3), along, ahead, up."""
        corners = [(0.0, 0.0)] + ([tuple(self.knee)] if self.knee else []) + [tuple(self.middle)]
        way = dense(bent([(x, y, 0.0) for x, y in corners], [0.0] + [0.25] * (len(corners) - 2) + [0.0], 12) if len(corners) > 2 else np.array([(x, y, 0.0) for x, y in corners]), 0.012)[:, :2]
        t = lengths(way) / lengths(way)[-1]
        h = np.stack([self.glass(self.axis, way, q) for q in np.linspace(0, 1, 13)]).max(0) + clear
        if self.body:
            h = np.maximum(h, self.body(*self.at(self.axis, way, 0.0)) + 0.009)         # parked it lies over the scuttle too
        lift = 0.012
        z = lift + (float(np.interp(0.5, S, self.z)) + over - lift) * t
        need = np.clip(h - z, 0, None) * smooth(t / 0.18)
        need = np.interp(t, t[::4], np.maximum.reduceat(need, np.arange(0, len(t), 4))) if len(t) > 8 else need
        for _ in range(40):
            need[1:-1] = np.maximum(need[1:-1], 0.5 * (need[:-2] + need[2:]) - 1e-4)
        return np.c_[way, z + need]

    def car(self, line, share=0.0):
        p, up = self.at(self.axis, np.asarray(line)[:, :2], share)
        return p + np.asarray(line)[:, 2:] * up


def smooth(t):
    t = np.clip(t, 0.0, 1.0)
    return t * t * (3 - 2 * t)


def solid(w, kind, seed):
    """The wiper parked, in the car: rubber, holder, clip, arm, cap."""
    n = w.axis
    foot = w.place(0.0)
    long = np.linalg.norm(foot[-1] - foot[0])
    if kind == "yoke":
        made = sweep(foot + n * 0.0050, np.array([(-0.0009, -0.0048), (0.0009, -0.0048), (0.0013, 0.0006), (0.0034, 0.0022), (0.0034, 0.0046), (-0.0034, 0.0046), (-0.0034, 0.0022), (-0.0013, 0.0006)]), up=n, mat="C_WiperRubber")
        def yoke(a, b, rise, wide, h):
            u = np.linspace(0, 1, 26)
            q = np.stack([np.interp(a + (b - a) * u, S, foot[:, i]) for i in range(3)], 1) + n * (h + rise * np.sin(np.pi * u) ** 0.7)[:, None]
            return sweep(q, box2(wide, 0.0042, 0.0010), up=n, scale=np.stack([0.55 + 0.45 * np.sin(np.pi * u), np.ones(len(u))], 1), mat="C_WiperArm")
        made += yoke(0.13, 0.87, 0.0150, 0.0105, 0.0125) + yoke(0.02, 0.29, 0.0055, 0.0078, 0.0098) + yoke(0.71, 0.98, 0.0055, 0.0078, 0.0098)
        for s in (0.02, 0.29, 0.71, 0.98):                                              # the claws that hold the rubber
            p, q = (np.array([np.interp(k, S, foot[:, i]) for i in range(3)]) for k in (s - 0.012, s + 0.012))
            made += block(np.linalg.norm(q - p), 0.0094, 0.0062, 0.0012, 0.0008, mat="C_WiperArm").at(frame(0.5 * (p + q) + n * 0.0056, n, np.cross(n, q - p)))
        over, clip, head, tip = 0.0295, (0.030, 0.0115, 0.0085), (0.0180, 0.0100), (0.0072, 0.0044)
    else:
        wedge = np.array([(-0.0009, -0.0048), (0.0009, -0.0048), (0.0013, 0.0004), (0.0052, 0.0016), (0.0052, 0.0044), (0.0034, 0.0098), (0.0014, 0.0122), (0.0002, 0.0118), (-0.0030, 0.0064), (-0.0056, 0.0042), (-0.0056, 0.0016), (-0.0013, 0.0004)])
        thin = np.clip(np.minimum(S, 1 - S) / 0.10, 0, 1) ** 0.6
        made = sweep(foot + n * 0.0050, wedge, up=n, scale=np.stack([0.72 + 0.28 * thin, 0.80 + 0.20 * thin], 1), mat="C_WiperRubber")
        for s, size in ((0.006, 0.012), (0.994, 0.012)):                                # the end caps
            p, q = (np.array([np.interp(k, S, foot[:, i]) for i in range(3)]) for k in (s - size / long / 2, s + size / long / 2))
            made += block(size, 0.0112, 0.0098, 0.0022, 0.0014, mat="C_WiperArm").at(frame(0.5 * (p + q) + n * 0.0050, n, np.cross(n, foot[-1] - foot[0])))
        over, clip, head, tip = 0.0225, (0.062, 0.0165, 0.0150), None, None
    ahead = unit(np.cross(n, foot[24] - foot[16]))
    mid = foot[20]
    made += block(clip[0], clip[1], clip[2], 0.0035, 0.0018, mat="C_WiperArm").at(frame(mid + n * (over - clip[2] + 0.001), n, ahead))
    way = w.car(w.arm(over=over))
    t = lengths(way) / lengths(way)[-1]
    if kind == "yoke":
        # A pressed head as far as the hinge, then a flat rod that hooks into the yoke.
        k = t <= 0.40
        made += sweep(way[k], box2(*head, 0.0026), up=n, scale=np.stack([np.interp(t[k], [0, 0.05, 0.40], [1.10, 1.12, 0.66]), np.interp(t[k], [0, 0.40], [1.15, 0.80])], 1), ends="round", round_end=0.004, mat="C_WiperArm")
        k = t >= 0.37
        made += sweep(way[k], box2(*tip, 0.0014), up=n, mat="C_WiperArm", ends="round", round_end=0.0018)
        p = way[np.argmin(np.abs(t - 0.385))]
        made += pipe(np.array([p - ahead * 0.0078, p + ahead * 0.0078]), 0.0030, 12, ends="round", mat="C_WiperArm")     # the hinge's pin
    else:
        made += sweep(way, box2(0.0200, 0.0092, 0.0028), up=n, scale=np.stack([np.interp(t, [0, 0.06, 0.45, 1.0], [1.12, 1.16, 0.92, 0.66]), np.interp(t, [0, 0.45, 1.0], [1.15, 1.0, 0.80])], 1), ends="round", round_end=0.004, mat="C_WiperArm")
    a = way[0]
    cap = [(0.0, -0.030), (0.0165, -0.030), (0.0165, 0.0050), (0.0120, 0.0100), (0.0, 0.0112)] if kind == "yoke" else [(0.0, -0.030), (0.0150, -0.030), (0.0150, 0.0058), (0.0115, 0.0088), (0.0, 0.0094)]
    return made + lathe(bent(cap, [0, 0, 0.0028, 0.004, 0], 4), 36, mat="C_WiperArm").at(frame(a, n, (0, 1, 0)))


# --- what the driver sees of it ---------------------------------------------------------------------------------------------------------------------------------------------------
def fan(w, eye, edge):
    """The fan of the shader's plane that a wiper clears as the driver sees it: spindle (x, up), reach, inner end, the line's offset, rest, top (radians), and how far the blade strays from it."""
    shares = np.linspace(0, 1, 21)
    seen = []
    for q in shares:
        p = w.place(q, 0.002)
        way = p - eye
        p = eye + way * w.pane.hit(np.broadcast_to(eye, p.shape), way, np.full(len(p), 0.98))[:, None]
        seen.append(np.stack([p[:, 0], (edge[0] - p[:, 1]) * math.cos(RISE) + (p[:, 2] - edge[1]) * math.sin(RISE)], 1))
    seen = np.stack(seen)
    def model(v):
        b, u = (v[5] + (v[6] - v[5]) * shares)[:, None], v[2] + (v[3] - v[2]) * S[None]
        return np.stack([v[0] + u * np.cos(b) - v[4] * np.sin(b), v[1] + u * np.sin(b) + v[4] * np.cos(b)], -1)
    v = np.array([w.foot[0], (edge[0] - w.foot[1]) * math.cos(RISE), *w.ends, w.off, math.radians(w.rest), math.radians(w.top)])
    for _ in range(40):
        miss = (model(v) - seen).ravel()
        slope = np.stack([(model(v + e) - model(v - e)).ravel() / 2e-5 for e in np.eye(7) * 1e-5], 1)
        v = v - np.linalg.lstsq(slope, miss, rcond=None)[0]
    off = np.linalg.norm(model(v) - seen, axis=-1)
    # A straight line cannot follow a blade that is seen bent: the fan's edges go to where its outer three quarters and its tip do come, for a drop that stays where the blade has
    # just passed shows more than a drop too few beyond it.
    d = seen - v[:2]
    r = np.linalg.norm(d, axis=-1)
    angle = np.arctan2(d[..., 1], d[..., 0]) - np.arcsin(np.clip(v[4] / r, -1, 1))
    out = S >= 0.25
    top, rest, reach = max(v[6], min(angle[-1][out].max(), v[6] + 0.06)), min(v[5], max(angle[0][out].min(), v[5] - 0.06)), max(math.hypot(v[3], v[4]), np.percentile(r[:, -1], 80))
    log(f"    the fan's edges go {math.degrees(top - v[6]):.1f} degrees past the fitted turn, {math.degrees(v[5] - rest):.1f} under its rest, {1000 * (reach - math.hypot(v[3], v[4])):.0f} mm past its reach")
    return dict(pivot=(v[0], v[1]), reach=reach, inner=math.hypot(v[2], v[4]), off=v[4], rest=rest, top=top), off


def nearest(a, b):
    """How near two wipers come over a sweep, their middle lines, millimetres; and where it is nearest: the share, the two places."""
    out, where = [], []
    for q in np.linspace(0, 1, 21):
        p, r = (np.vstack([w.place(q, 0.008), w.car(w.arm(), q)]) for w in (a, b))
        far = np.sqrt(((p[:, None] - r[None]) ** 2).sum(-1))
        i, j = np.unravel_index(far.argmin(), far.shape)
        out.append(1000 * far.min())
        where.append((round(float(q), 2), "blade" if i < len(S) else "arm", p[i].round(3).tolist(), "blade" if j < len(S) else "arm", r[j].round(3).tolist()))
    return np.array(out), where[int(np.argmin(out))]


def buried(car, w):
    """How far blade and arm (their middle lines, but for the arm's root on the scuttle) lie under the car's skin, parked and over the sweep: (under the body, under the glass), millimetres, and the deepest place."""
    out = {}
    for q in np.linspace(0, 1, 11):
        for name, line in (("blade", w.place(q, 0.002)[::2]), ("arm", w.car(w.arm()[4:], q)[::2])):
            for p in line:
                for what in ("body", "glass"):
                    hit = car.shell.ray(p, w.axis, what, True)
                    deep = 0.0 if hit is None or hit[0] > 0.12 else 1000 * hit[0]
                    for when in ("parked", "sweep") if q == 0 else ("sweep",):
                        if deep > out.get((when, what), (0.5,))[0]:
                            out[when, what] = (round(deep), name, round(float(q), 1), p.round(3).tolist(), hit[2])
    return out


def body(car, lip):
    """How high the car's body stands over places along a direction, metres (-1: none there); lip: the node that an arm comes out from under, a bonnet's rear edge."""
    def over(places, up):
        out = []
        for p in places:
            hit = car.shell.ray(p + 0.12 * up, -up, "body", True)
            out.append(-1.0 if hit is None or hit[0] > 0.20 or lip and re.search(lip, hit[2]) else 0.12 - hit[0])
        return np.array(out)
    return over


def take_out(car, node, whole=None):
    """Takes the model's own wipers out, by their node's name; whole: a box (low, high): they are pieces of a bigger mesh, those that lie in it altogether. Returns the rule for cars_join.py."""
    from cars_join import lie_in
    tri, nodes, mat, tops = car._old
    gone, rule = np.array([any(re.search(node, x) for x in str(t).split("\n")) for t in tops]), {"node": node}
    if whole:
        gone[gone] = lie_in(tri[gone], *whole)
        (a, b, c), (d, e, f) = whole
        rule["whole"] = [[a, c, -e], [d, f, -b]]
    log(f"  out of the old model: {int(gone.sum())} triangles, {tri[gone].min((0, 1)).round(3).tolist() if gone.any() else ''} to {tri[gone].max((0, 1)).round(3).tolist() if gone.any() else ''}")
    car._old, car._shell = (tri[~gone], nodes[~gone], mat[~gone], tops[~gone]), None
    return rule


def make(key, to):
    said = CARS[key]
    car = start(key)
    eye = seat(key, car)
    rules = [take_out(car, **rule) for rule in said["drop"]]
    for folder in ("parts", "outside"):                                                 # what the makers of the cabin and the outside take out of the model is not there either
        path = os.path.join(IMPORT, "Cars", folder, f"{key}.json")
        if os.path.exists(path):
            car.rules += [r for r in json.load(open(path, encoding="utf-8")).get("drop", []) if set(r) <= {"node", "material", "box", "keep_box", "cut"}]
    car._shell = None
    pane, edge = windscreen(car, *said["glass"]), cowl(car, eye)
    log(f"{key}: {100 * pane.share:.0f} % of the windscreen lies within {1000 * pane.miss:.1f} mm of a smooth surface; its lower edge at y {edge[0]:.4f}, z {edge[1]:.4f}; eyes {np.round(eye, 4).tolist()}")
    # Out in the sun, square to a low one: as black as the cabin's plastics (0.032, and the rubber with all of its colour in the body) they were lighter than the road at sunrise, like varnished wood.
    car.material("C_WiperArm", "plastic_fine", 0.022, rough=1.12, bump=0.4, specular=0.20, lean=0.52, sheen=0.3)
    car.material("C_WiperRubber", "rubber", 0.022, specular=0.20, lean=0.52, sheen=0.3)
    pair, rows, record = {}, [], {}
    for i, side in enumerate("LR"):
        x, y = said[side]["pivot"]
        under = car.shell.ray((x, y, float(pane.z(x, y)) + 0.30), (0, 0, -1), "body", True)
        around = [(x, y)] + ([] if said.get("lip") else [(x + 0.028 * math.cos(a), y + 0.028 * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 13)[:-1]])
        above = [h[1][2] - float(pane.z(*c)) for c in around for h in [car.shell.ray((*c, float(pane.z(*c)) + 0.30), (0, 0, -1), "body", True)] if h is not None]
        stands = float(np.clip(np.percentile(above, 60), -0.010, 0.045)) if above else 0.0          # on the rim of the hole its spindle comes out of
        log(f"  {side}: the spindle stands on {under and under[2:]}, {1000 * stands:.0f} mm over the glass's run")
        w = pair[side] = Wiper(pane, stands=stands, body=body(car, said.get("lip")), **said[side])
        f = frame(w.foot, w.axis, (0, -0.86, 0.51))
        car._single(f"Wiper_{side}", f, solid(w, said["kind"], i).at(np.linalg.inv(f)), True)
        cleared, off = fan(w, eye, edge)
        log(f"  {side}: axis {w.axis.round(4).tolist()}; off the glass parked {1000 * w.away[0].min():.0f} to {1000 * w.away[0].max():.0f} mm, over the sweep {1000 * w.away.min():.0f} to {1000 * w.away.max():.0f}; "
            f"the fan strays from the blade by {1000 * off.mean():.0f} mm in the mean, {1000 * off.max():.0f} at most")
        edges = [pane.margins(w.place(q)) for q in (0.0, 1.0)]
        log(f"    inside the pane's edges: parked {100 * np.nanmin(edges[0]):.0f} cm, at the turn {100 * np.nanmin(edges[1]):.0f} cm (beyond its foot or head: {int(np.isnan(edges[0][:, 0]).sum())} and {int(np.isnan(edges[1][:, 0]).sum())} of {len(S)} places)")
        log(f"    under the skin, mm: {buried(car, w) or 'nothing'}")
        rows.append(f"FBlade{{ FVector2f({cleared['pivot'][0]:.3f}f, {cleared['pivot'][1]:.3f}f), {cleared['reach']:.3f}f, {cleared['top']:.3f}f, {cleared['rest']:.3f}f, false, {cleared['inner']:.3f}f, {cleared['off']:.3f}f }}")
        record[side] = dict(turn=said[side]["top"] - said[side]["rest"], **{k: np.round(v, 4).tolist() for k, v in cleared.items()})
    near, where = nearest(pair["L"], pair["R"])
    log(f"  the two come within {near.min():.0f} mm of each other (over the sweep {near[::4].round(0).astype(int).tolist()}), {where}")
    log(f'cars.py: "{key}": {{"L": ({record["L"]["turn"]:.1f}, 1.0), "R": ({record["R"]["turn"]:.1f}, 1.0)}}')
    for k, row in enumerate(rows):
        log(f"GlpWindscreen.cpp: Pair[{k}] = {row};")
    car.finish(occlusion=False, to=to, wear=0.6)
    path = os.path.join(to, f"{key}.json")
    json.dump({"drop": rules, "wipers": record, "cowl": np.round(edge, 4).tolist()}, open(path, "w", encoding="utf-8"), indent=1)


if __name__ == "__main__":
    asked = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    folder = next((a[3:] for a in asked if a.startswith("to=")), OUT)
    for name in [a for a in asked if "=" not in a] or CARS:
        make(name, folder)
