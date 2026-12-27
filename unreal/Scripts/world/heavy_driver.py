"""The men at the wheel of the traffic's truck and school bus (heavy_truck.py and heavy_bus.py call seat_him) and, dressed by the same hand (wear), those in the traffic's copies of the cars
(civil_driver.py). One sees them through glass, from five metres and more.

The body, its pose and the cloth are driver.py's: MakeHuman's base mesh (CC0), posed joint by joint to the seat and the rim, the garment simulated while he sits down. That one wears a
racing overall and a helmet; here are a working man's things instead: a shirt with its sleeves turned up, jeans, a cap, sunglasses, his own hands and face."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from heavy_lib import *  # noqa: E402,F403
os.environ.setdefault("GLP_WORK", os.path.join(OUT, "_src", "driver"))      # driver.py keeps the simulated cloth there, for the next build
import driver as man  # noqa: E402

look("skin", "matt", (0.425, 0.245, 0.165), 0.52, dust=0.0)
look("jeans", "matt", (0.040, 0.060, 0.105), 0.92, dust=0.1)
look("shades", "matt", (0.010, 0.011, 0.012), 0.06, dust=0.0)


class Place(man.Car):
    """The seat, the wheel and what stands round them, read from the vehicle as far as it is built (driver.Car reads a car's file)."""

    def __init__(self, key, car, hub, out, radius, tube, eye, seat):
        self.key, self.eye = key, np.array(eye, float)
        self.hub, self.axis, self.side = np.array(hub, float), man.unit(out), np.array([1.0, 0.0, 0.0])
        self.up = np.cross(self.axis, self.side)
        self.rim, self.rim_a, self.rim_b, self.rim_h = radius, tube, tube, 0.0
        T, glass, sits = [], [], []
        for node in ("Body", "Inside", "Glass"):
            for g, _ in car.nodes.get(node, []):
                t = g.P[g.T]
                near = (np.abs(t.mean(1) - self.eye) < (0.75, 1.2, 1.5)).all(1)
                T.append(t[near])
                glass.append(np.full(near.sum(), node == "Glass"))
                sits.append(np.isin(np.array(g.names)[g.M[near]], [seat]) & (node == "Inside"))
        self.T, glass, sits = np.concatenate(T), np.concatenate(glass), np.concatenate(sits)
        q = self.T.mean(1) - self.hub
        h = q @ self.axis
        wheel = (np.linalg.norm(q - h[:, None] * self.axis, axis=1) < radius + 0.03) & (h > -0.30) & (h < 0.05) & ~sits
        self.whole, self.top, self.mat = ~wheel, np.where(wheel, "Steering", "Rest"), np.where(glass, "GLP_Glass", "Rest")
        self.is_seat = sits
        self.solid = man.tree_of(self.T[self.whole & ~glass])
        near = self.T.mean(1)
        self.seat_T = self.T[sits & (np.abs(near[:, 0] - self.eye[0]) < 0.34) & (np.abs(near[:, 1] - self.eye[1]) < 0.60)]
        self.seat = man.tree_of(self.seat_T)
        self._cushion()


def part(P, F, mat, keep):
    """The faces of a net that are kept, as a solid's skin; also says which points are left."""
    used, t = np.unique(F[keep], return_inverse=True)
    return man.quad_geo(P[used], t.reshape(-1, F.shape[1]), mat), used


def step(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def seat_him(car, key, hub, out, radius, eye, seat, shirt, cap, hair=(0.110, 0.130, 0.140), tube=0.0125, tall=1.72, fine=2, lap=True, **want):
    """Puts a man into the vehicle's node Inside. shirt: a look's name; cap: (its colour, its front's colour); hair: its colour as a share of the skin's; lap: whether one can see it."""
    t0 = time.time()
    os.makedirs(man.work_folder(), exist_ok=True)
    place = Place(key, car, hub, out, radius, tube, eye, seat)
    man.CARS[key] = {"tall": tall, **want}
    figure = man.Figure(tall)
    how = man.posture(figure, place, {**man.USUAL, "look": (3.0, 0.5), **man.CARS[key]})
    R, full, at, hips, notes = man.seated(figure, place, how)
    say(f"{key}: hips {hips.round(3).tolist()}, eyes {((at['eye.L'] + at['eye.R']) / 2).round(3).tolist()} (looked for near {list(eye)}), backrest {place.lean:.1f} deg, {json.dumps(notes)}")
    look(f"cap_{key}", "matt", 1.0, 0.85, dust=0.15)
    wear(lambda geo, **kw: car.add("Inside", geo, **kw), figure, place, how, (R, full, at, hips), shirt, f"cap_{key}", cap, hair, fine=fine, lap=lap)
    say(f"{key}: seated and dressed after {time.time() - t0:.0f} s")
    return place


def wear(add, figure, place, how, posed_as, shirt, cloth, cap, hair, fine=2, lap=True, shades=True, iris=(0.050, 0.028, 0.016), press=None):
    """Dresses a man who sits; add(geo, size=, angle=) takes the pieces, whose materials are shirt, "jeans", "skin", cloth (the cap's), "shades", "chrome", and "hair" and "eyes" where he has them. posed_as: the
    rotations, the frames, the joints and the hips of driver.seated. cap: its colour and its front's, None: his own hair, short. shades: sunglasses; without them one sees his eyes. press: what lies on the
    garment (a belt) and presses it down, a function of its points."""
    R, full, at, hips = posed_as
    P, rest = figure.skin(full, at), figure.P
    # === the shirt and the jeans: one garment, simulated, divided at the belt; the sleeves turned up under the elbow, the legs ending at the knee, which nobody sees
    garment, worn = man.dressed(figure, place, how, R, hips)
    if fine < 2:
        garment = man.Overall(figure, 1)
        worn = worn[: len(garment.rest)] if len(worn) != len(garment.rest) else worn
    q, F = garment.skin0, garment.F
    N = man.normals_of(worn, F)
    arm = np.zeros(len(q))
    for s, sign in (("L", -1.0), ("R", 1.0)):
        elbow, wrist = figure.head(f"lowerarm01.{s}"), figure.head(f"wrist.{s}")
        t = (q - elbow) @ (wrist - elbow) / ((wrist - elbow) @ (wrist - elbow))
        side = np.sign(q[:, 0]) == sign
        beside = np.linalg.norm(q - elbow - np.clip(t, 0, 1)[:, None] * (wrist - elbow), axis=1) < 0.13
        arm = np.where(side & beside & (np.abs(q[:, 0]) > 0.20), np.maximum(arm, t), arm)
    worn = worn + N * (0.0055 * step(arm, 0.07, 0.10))[:, None]
    if press is not None:
        worn = press(worn)
    waist, knee = figure.head("spine05")[2] - 0.010, figure.head("lowerleg01.L")[2] + 0.02
    z, reach = q[F][:, :, 2].mean(1), arm[F].mean(1)
    deep = np.maximum(np.nan_to_num(place.into_back(worn), nan=-1.0), np.nan_to_num(place.into_cushion(worn), nan=-1.0))[F].min(1)
    # The collar stands open: cut lower at the throat than at the nape.
    open_ = (q[F][:, :, 2].max(1) > figure.head("neck01")[2] + 0.030 - 0.055 * step(q[F][:, :, 1].mean(1), figure.head("neck01")[1] - 0.02, figure.head("neck01")[1] + 0.07)) & (np.abs(q[F][:, :, 0].mean(1)) < 0.11)
    seen = (deep < 0.015) & (reach < 0.30) & ~open_
    for mat, keep in ((shirt, z > waist), ("jeans", (z <= waist) & (z > knee) & lap)):
        if not keep.any():
            continue
        g, used = part(worn, F, mat, keep & seen)
        fold = 1.0 + 0.10 * (noise3(q[used], 0.030, 5, 2) - 0.5) * 2
        front = (mat == shirt) & (np.abs(q[used][:, 0]) < 0.013) & (N[used][:, 1] > 0.2)      # the placket down the front, a little darker at its edge
        add(g.tint(fold * np.where(front, 0.80, 1.0)), size=0.3, angle=70.0)
    # === the head and the hands, from the body's own net
    body = np.array(figure.groups["body"], int)
    c = rest[body].mean(1)
    head0, eyes = figure.head("head"), (figure.head("eye.L") + figure.head("eye.R")) / 2
    pose = lambda g: g.like(P=(g.P - head0) @ full["head"].T + at["head"])
    collar = figure.head("neck01")[2] - 0.075
    of_head = (c[:, 2] > collar) & (np.abs(c[:, 0]) < 0.105)
    line = lambda p: eyes[2] + 0.050 + 0.21 * np.clip(p[:, 1] - eyes[1], -0.2, 0.02)            # the cap's rim: over the brows, lower behind
    if cap is None:
        # The hair's: high over the brow, round the temples, down before the ear, over it and behind it to the nape.
        crown0 = np.array([0.0, eyes[1] - 0.080])
        def line(p):
            around = np.degrees(np.abs(np.arctan2(p[:, 0] - crown0[0], p[:, 1] - crown0[1])))
            return eyes[2] + np.interp(around, (0, 24, 44, 60, 76, 92, 112, 128, 180), (0.066, 0.068, 0.058, 0.026, 0.000, 0.024, 0.016, -0.050, -0.066))
    # The head's net once more divided, so that beard and hair end softly.
    ids, t = np.unique(body[of_head & ~(c[:, 2] > line(c) + 0.012)], return_inverse=True)
    net = man.Refined(t.reshape(-1, 4), len(ids), fine - 1)
    v, posed, FH = net.apply(rest[ids]), net.apply(P[ids]), net.faces
    mouth = (rest[np.unique(np.array(figure.groups["helper-upper-teeth"]))][:, 2].min() + rest[np.unique(np.array(figure.groups["helper-lower-teeth"]))][:, 2].max()) / 2
    skin = np.ones((len(v), 3))
    y0 = v[:, 1].max() - 0.055
    lips = np.exp(-(((v[:, 2] - mouth) / 0.0065) ** 2 + (v[:, 0] / 0.021) ** 4)) * (v[:, 1] > y0)
    skin *= mixed(np.ones((len(v), 3)), np.array([0.80, 0.56, 0.56]), np.clip(lips, 0, 1))
    beard = step(v[:, 2], mouth + 0.020, mouth - 0.004) * step(v[:, 1], eyes[1] - 0.085, eyes[1] - 0.055) * step(v[:, 2], mouth - 0.085, mouth - 0.060) * (1 - np.clip(lips, 0, 1))
    skin *= mixed(np.ones((len(v), 3)), np.array([0.62, 0.66, 0.74]), 0.8 * beard)
    ruddy = np.exp(-(((np.abs(v[:, 0]) - 0.040) / 0.020) ** 2 + ((v[:, 2] - (eyes[2] - 0.035)) / 0.018) ** 2)) * (v[:, 1] > y0 - 0.02) + np.exp(-((v[:, 0] / 0.016) ** 2 + ((v[:, 2] - (eyes[2] - 0.040)) / 0.016) ** 2)) * (v[:, 1] > y0)
    skin *= mixed(np.ones((len(v), 3)), np.array([1.06, 0.80, 0.78]), np.clip(ruddy, 0, 1))
    behind = step(v[:, 1], eyes[1] - 0.095, eyes[1] - 0.110) * step(v[:, 2], eyes[2] - 0.085, eyes[2] - 0.070)
    burns = step(np.abs(v[:, 0]), 0.058, 0.064) * step(v[:, 1], eyes[1] - 0.050, eyes[1] - 0.058) * step(v[:, 1], eyes[1] - 0.092, eyes[1] - 0.080) * step(v[:, 2], eyes[2] - 0.045, eyes[2] - 0.035)
    grown_hair = np.clip(np.maximum(behind, burns), 0, 1) * (v[:, 2] > figure.head("neck01")[2])
    ear = (np.abs(v[:, 0]) > 0.072) & (v[:, 1] < eyes[1] - 0.060) & (v[:, 1] > eyes[1] - 0.115) & (v[:, 2] < eyes[2] + 0.022) & (v[:, 2] > eyes[2] - 0.055)
    grown_hair = np.where(ear, 0, grown_hair)
    grown_hair = man.smoothed(grown_hair, FH, 2, 0.5)
    grown = v + man.normals_of(v, FH) * (grown_hair * (0.003 + 0.004 * noise3(v, 0.008, 3, 2)))[:, None]
    grown = (grown - head0) @ full["head"].T + at["head"]
    # The neck bends with the spine, the head goes with its own bone alone.
    stiff = step(v[:, 2], collar + 0.085, collar + 0.13)[:, None]
    strands = np.array(hair, float) * (0.7 + 0.6 * noise3(v, (0.004, 0.004, 0.02), 9, 2))[:, None]
    add(man.quad_geo(posed * (1 - stiff) + grown * stiff, FH, "skin").tint(mixed(skin, strands, grown_hair)), size=0.3, angle=75.0)
    for s, sign in (("L", -1.0), ("R", 1.0)):
        elbow, wrist = figure.head(f"lowerarm01.{s}"), figure.head(f"wrist.{s}")
        t = (c - elbow) @ (wrist - elbow) / ((wrist - elbow) @ (wrist - elbow))
        g, used = part(P, body, "skin", (c[:, 0] * sign > 0.20) & (t > 0.10) & (np.linalg.norm(c - wrist, axis=1) < 0.34))
        add(g.tint(0.96, 0.92, 0.90), size=0.3, angle=70.0)
    # === the cap: the head's own shape over the rim line, let out, its front standing up; the peak
    used, t = np.unique(body[of_head & (c[:, 2] > line(c) - 0.002)], return_inverse=True)
    more = man.Refined(t.reshape(-1, 4), len(used), fine)
    base, FC = more.apply(rest[used]), more.faces
    middle = np.array([0.0, eyes[1] - 0.080, 0.0])
    flat = base[:, :2] - middle[:2]
    azimuth = np.degrees(np.arctan2(flat[:, 0], flat[:, 1]))
    height = base[:, 2] - line(base)
    n = man.normals_of(base, FC)
    if cap is None:
        # Two to three centimetres of it, combed back and to one side, thin at its edge.
        lock = noise3(base * (1.0, 0.45, 1.0), (0.010, 0.030, 0.016), 21, 3)
        thick = step(height, -0.002, 0.030) * (0.010 + 0.012 * step(height, 0.02, 0.09) + 0.012 * (lock - 0.5))
        hairs = man.smoothed(base + n * np.maximum(thick, 0.0005)[:, None] + np.array([0.004, -0.003, 0.0]) * step(height, 0.02, 0.08)[:, None], FC, 2, 0.4)
        shade = (0.62 + 0.75 * noise3(base * (1.0, 0.35, 1.0), (0.005, 0.030, 0.012), 22, 2)) * (0.80 + 0.20 * step(height, 0.0, 0.02))
        add(pose(man.quad_geo(hairs, FC, "hair").tint(shade)), size=0.3, angle=80.0)
        hats(add, figure, pose, eyes, shades, iris)
        return
    up_front = step(np.cos(np.radians(azimuth)), 0.25, 0.80) * step(height, 0.012, 0.055)
    crown = base + n * (0.0085 + 0.004 * step(height, 0.0, 0.03))[:, None] + np.array([0.0, 0.010, 0.016]) * up_front[:, None]
    edge = man.edges_of(FC)
    rim = np.zeros(len(crown), bool)
    rim[np.unique(edge[0][edge[1] == 1])] = True
    crown = man.smoothed(crown, FC, 10, 0.5, np.where(rim, 0.6, 0.0))
    crown[rim, 2] = line(crown[rim]) + 0.001                             # the net's zigzag cut to a clean band
    seams = np.min([np.abs((azimuth - a + 180) % 360 - 180) for a in (-125, -52, 52, 125, 180)], axis=0) * np.hypot(*flat.T) * math.pi / 180
    tone = np.where((np.abs(azimuth) < 52)[:, None], np.array(cap[1], float), np.array(cap[0], float))
    g = man.quad_geo(crown, FC, cloth).tint(tone * (1 - 0.30 * np.exp(-(seams / 0.0022) ** 2) * (height > 0.01))[:, None])
    add(pose(g), size=0.3, angle=60.0)
    top = crown[np.argmax(crown[:, 2])]
    add(pose(lathe(np.array([(0.007, -0.002), (0.006, 0.0025), (0.0005, 0.004)]), sides=12, mat=cloth).tint(*cap[0]).at(frame(top, out=(0, 0, 1), up=(0, 1, 0)))), size=0.3)
    u = np.linspace(-1, 1, 25)
    border = crown[rim]
    a_ = np.arctan2(border[:, 0] - middle[0], border[:, 1] - middle[1])
    order = np.argsort(a_)
    ang = np.radians(56) * u
    # The rim's own points zigzag with the net; the peak follows a smooth line through them.
    near = np.abs(a_) < 1.25
    r_in = np.polyval(np.polyfit(a_[near] ** 2, np.hypot(border[:, 0] - middle[0], border[:, 1] - middle[1])[near], 2), ang ** 2)
    z_in = np.polyval(np.polyfit(a_[near] ** 2, border[:, 2][near], 2), ang ** 2)
    rows = []
    for w in np.linspace(0, 1, 8):
        far = r_in - 0.004 + 0.0 * w
        x, y = far * np.sin(ang) * (1 + 0.02 * w), middle[1] + far * np.cos(ang) + 0.074 * w * np.sqrt(np.clip(1 - (0.93 * u) ** 2, 0, 1)) ** 0.85
        rows.append(np.c_[x, y, z_in + 0.004 - 0.016 * w - 0.026 * u ** 2 * w])
    peak = facing(strip(np.stack(rows), mat=cloth), (0, eyes[1] + 0.1, eyes[2] + 1.0)).tint(*cap[0])
    add(pose(peak + peak.flip().tint(0.45).move(z=-0.0026)), size=0.3, angle=60.0)
    hats(add, figure, pose, eyes, shades, iris)


def hats(add, figure, pose, eyes, shades, iris):
    """What he has before his eyes: sunglasses, or nothing but the eyes themselves."""
    if not shades:
        for s in "LR":
            e = figure.head(f"eye.{s}")
            r = 0.0118
            t = np.radians(np.array([0.0, 10.0, 22.0, 26.0, 60.0, 100.0]))
            globe = lathe(np.column_stack([np.maximum(r * np.sin(t), 1e-5), r * np.cos(t)])[::-1], sides=16, mat="eyes").at(frame(e + (0.0, 0.0010, 0.0), out=(0, 1, 0), up=(0, 0, 1)))
            off = np.degrees(np.arccos(np.clip((globe.P - e)[:, 1] / np.maximum(np.linalg.norm(globe.P - e, axis=1), 1e-9), -1, 1)))
            add(pose(globe.tint(np.where((off < 11)[:, None], (0.010, 0.009, 0.009), np.where((off < 25)[:, None], np.array(iris, float), (0.52, 0.47, 0.44))))), size=0.3, angle=60.0)
        return
    for s, sign in (("L", -1.0), ("R", 1.0)):
        e = figure.head(f"eye.{s}")
        o = evenly(spline(np.array([(-0.0245, 0.014), (-0.002, 0.0205), (0.024, 0.0145), (0.029, 0.0), (0.019, -0.0215), (-0.003, -0.0265), (-0.0215, -0.012), (-0.0245, 0.014)]), 0.003), 0.004) * (sign, 1)
        f = frame(e + (sign * 0.0015, 0.0275, -0.002), out=(sign * 0.13, 1.0, -0.10), up=(0, 0, 1))
        flip = f[:3, 0] @ np.array([1.0, 0, 0]) < 0
        o = o * (-1, 1) if flip else o
        glass = facing(sheet2(o[:-1], mat="shades"), (0, 0, 9.0))
        add(pose((glass + glass.flip().move(z=-0.0012) + pipe(np.c_[o, np.zeros(len(o))], 0.0011, 6, mat="chrome")).at(f)), size=0.3)
        add(pose(pipe(np.array([e + (sign * 0.030, 0.021, 0.008), e + (sign * 0.040, 0.004, 0.009), (sign * 0.0805, eyes[1] - 0.095, eyes[2] + 0.004)]), 0.0014, 6, mat="chrome")), size=0.3)
    a, b = figure.head("eye.L"), figure.head("eye.R")
    add(pose(pipe(np.array([a + (0.0215 - 0.0, 0.0305, 0.007), (a + b) / 2 + (0, 0.034, 0.010), b + (-0.0215, 0.0305, 0.007)]), 0.0012, 6, mat="chrome")), size=0.3)


if __name__ == "__main__":                                                           # a trial: the truck's seat with him in it, seen from close by, no glass
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else ["truck"]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if args[0] == "truck":
        import heavy_truck as made
        car = Vehicle("trial", 0.925, -5.745, seed=2)
        made.seats(car)
        made.at_the_wheel(car)
        aim = (-0.42, -1.15, 1.85)
    else:
        import heavy_bus as made
        car = Vehicle("trial", 0.925, -9.805, seed=6)
        made.drivers_place(car)
        made.at_the_wheel(car)
        aim = (-0.48, -1.18, 2.10)
    car.finish(samples=0, write=False)
    a = np.array(aim)
    views(car, {f"{args[0]}_near": (a + (0.75, 1.35, 0.12), a, 38), f"{args[0]}_left": (a + (-1.6, 0.35, 0.05), a, 34), f"{args[0]}_ahead": (a + (-0.30, 2.6, 0.10), a, 22)}, size=(900, 760), samples=24)
