"""The traffic's school bus: a North American conventional bus of the 1980s on the truck's own chassis: blender --background --factory-startup --python heavy_bus.py -- [view names | quick]

Sizes: body 2.44 m (96 in) wide, roof 3.07 m, floor 1.09 m, 11 rows on a pitch of 0.72 m, wheelbase 6.30 m (248 in), 10.7 m from bumper to bumper; the colour is National School Bus Glossy
Yellow. They are those of the buses for 65 pupils; the shapes were judged by photographs, nothing was taken over from any model. The district is invented, and there is no maker's badge."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from heavy_lib import *  # noqa: E402,F403

BASE = 6.30
FRONT, BACK = -0.36, -9.69                                        # the body's ends: under the windscreen, the rear wall
SKIRT, SILL, HEAD, FLOOR = 0.600, 1.935, 2.625, 1.16
FIRST, PITCH, PANE, COUNT = -1.70, 0.72, 0.640, 11                 # the windows: where the first begins, from one to the next, their width
DOOR = (-0.925, -1.625)
DISTRICT = "SAWBUCK VALLEY SCHOOL DISTRICT NO. 7"
RAILS = (1.868, 1.500, 1.240, 0.655)

look("yellow", "paint", (0.820, 0.470, 0.008), 0.36, fade=0.30, chips=0.25, rust=0.22, dust=0.8)
look("rail", "paint", 0.022, 0.42, chips=0.35, rust=0.15, dust=1.2)
look("print", "matt", 0.018, 0.5, dust=0.5)
look("sash", "metal", (0.46, 0.46, 0.46), 0.42, dust=0.7)
look("seat", "matt", (0.030, 0.052, 0.040), 0.50, dust=0.2)
look("wall", "matt", (0.33, 0.34, 0.30), 0.55, dust=0.3)
look("mat", "matt", 0.035, 0.80, dust=1.6)
look("wheel", "paint", 0.085, 0.50, chips=0.5, rust=0.5, dust=1.5)
look("stop", "paint", (0.40, 0.012, 0.010), 0.35, dust=0.4)
look("amber_lens", "matt", (0.56, 0.205, 0.008), 0.10, dust=0.2)   # the eight-way lamps: dark while they do not flash
look("warning", "matt", (0.20, 0.006, 0.005), 0.10, dust=0.2)

HALF = [(1.214, SKIRT), (1.222, 1.150), (1.222, 1.950), (1.206, 2.660), (1.165, 2.830), (1.035, 2.960), (0.690, 3.038), (0.0, 3.070)]
ROUND = [0, 3.0, 3.0, 0.60, 0.26, 0.42, 1.6, 9.0]


def section(y, dx=0.0, dz=0.0, lean=0.0):
    q = [(max(x - dx, 0.0), y - lean * max(z - 1.80, 0.0), z - dz * float(ramp(z, 2.45, 2.95))) for x, z in HALF]
    return [(-x, y_, z) for x, y_, z in q] + q[-2::-1]


def rivets(P, N, r=0.0065, h=0.0032, mat="yellow"):
    """Round heads at the points P on the normals N, six triangles each."""
    N = unit(N)
    a = unit(np.cross(N, np.where(np.abs(N[:, 1:2]) > 0.8, (1.0, 0, 0), (0, 1.0, 0))))
    b = np.cross(N, a)
    t = np.arange(6) * math.pi / 3
    ring = P[:, None] + r * (np.cos(t)[None, :, None] * a[:, None] + np.sin(t)[None, :, None] * b[:, None])
    Q = np.concatenate([ring, (P + h * N)[:, None]], 1).reshape(-1, 3)
    k = np.arange(len(P))[:, None] * 7
    i = np.arange(6)
    T = np.stack([k + i, k + (i + 1) % 6, np.broadcast_to(k + 6, (len(P), 6))], -1).reshape(-1, 3)
    return Geo(Q, T, Q[:, :2], mat=mat)


def outwards(g):
    """A piece of the shell with its faces away from the bus's middle line."""
    c = g.P[g.T].mean(1)
    n = np.cross(g.P[g.T[:, 1]] - g.P[g.T[:, 0]], g.P[g.T[:, 2]] - g.P[g.T[:, 0]])
    return g if (n * (c - np.c_[0 * c[:, 0], c[:, 1], np.full(len(c), 1.6)])).sum() > 0 else g.flip()


def visor(f, r=0.104, depth=0.105):
    """The hood over a warning lamp: a bent sheet, black, seen from both sides."""
    a = np.radians(np.linspace(-28, 208, 25))
    reach = depth * (0.42 + 0.58 * np.clip(np.sin(a), 0, 1) ** 0.7)
    rows = np.stack([np.stack([np.c_[r * np.cos(a), r * np.sin(a), np.zeros(25)], np.c_[r * np.cos(a), r * np.sin(a), reach]])])[0]
    g = strip(rows, mat="black")
    return (g + g.flip().move(z=0.0)).at(f)


def eight_way(car, f, side):
    """A pair of warning lamps on its black panel: red outside, amber inside."""
    car.add("Body", plate(box2(0.475, 0.262, 0.030, 4), 0.010, 0.003, step=0.12, mat="black").at(shifted(f, z=0.008)))
    for x, lens in ((side * 0.117, "warning"), (-side * 0.117, "amber_lens")):
        g = shifted(f, x=x, z=0.012)
        car.add("Body", round_lamp(g, 0.089, lens=lens, ring="black", proud=0.022))
        car.add("Body", visor(g))


def shell(car):
    ys = [(FRONT, 0.088, 0.190, 0.10), (FRONT - 0.035, 0.034, 0.085, 0.10), (FRONT - 0.10, 0.008, 0.028, 0.10), (FRONT - 0.24, 0.0, 0.0, 0.06), (FRONT - 0.42, 0, 0, 0.02), (FRONT - 0.60, 0, 0, 0), (-1.4, 0, 0, 0), (-3.4, 0, 0, 0), (-6.4, 0, 0, 0), (-8.6, 0, 0, 0), (-9.2, 0, 0, 0), (-9.42, 0, 0, 0), (BACK + 0.16, 0.0005, 0.0005, 0),
          (BACK + 0.070, 0.010, 0.014, 0), (BACK + 0.018, 0.045, 0.055, 0), (BACK, 0.092, 0.105, 0)]
    skin = loft([section(*q) for q in ys], ROUND + ROUND[-2::-1], 0.03, toward=(0, -5.0, 60.0))
    turned_ = lambda o: o if area2(o) > 0 else o[::-1]
    # The toe board and the wheel housings behind the front wheels: without them one looks through under the floor to the other side.
    toe = evenly(spline(np.array([(FRONT - 0.004, 1.352), (-0.480, 1.337), (-0.647, 1.241), (-0.767, 1.064), (-0.819, 0.862), (-0.829, SKIRT + 0.002)]), 0.03), 0.06)
    car.add("Body", facing(strip(np.stack([np.c_[np.full(len(toe), x), toe] for x in (-1.196, 0.0, 1.196)]), mat="dark"), (0, 1.0, 0.6)), size=0.3)
    side = lambda s, q, step=0.10, closed=True: skin.drop(np.array([(s * 3.0, y, z) for y, z in dense(np.array(q, float), step, closed)]), direction=(-s, 0, 0))
    # The sheets meet at every bow under a riveted band.
    bows = [FIRST + 0.040 - PITCH * k for k in range(COUNT + 1)]
    v_ = np.linspace(0.02, skin.V - 0.02, 60)
    lines = []
    for y in bows:
        lines.append(np.c_[np.full(60, skin.find((0.0, y, 3.07))[0]), v_])
    worked = skin.lifted(wave(0.0013, 0.55, 4))
    # The outline: the front wheel's arch, the entrance, the rear wheel's arch cut out of the lower edge on either side.
    a = np.radians(np.linspace(8, 172, 27))
    wheel = [(-BASE + 0.625 * math.cos(t), 0.515 + 0.615 * math.sin(t)) for t in a]
    front = [(FRONT - 0.004, 1.345), (-0.480, 1.330), (-0.640, 1.235), (-0.760, 1.060), (-0.812, 0.860), (-0.822, SKIRT + 0.002)]
    edge = {}
    for s in (-1, 1):
        q = evenly(spline(np.array(front), 0.03), 0.06).tolist()
        if s > 0:
            q += [(DOOR[0], SKIRT + 0.002), (DOOR[0], HEAD), (DOOR[1], HEAD), (DOOR[1], SKIRT + 0.002)]
        q += [(-BASE + 0.632, SKIRT + 0.002)] + wheel + [(-BASE - 0.632, SKIRT + 0.002), (BACK + 0.001, SKIRT + 0.002)]
        edge[s] = side(s, q, 0.30, False)
    e = 0.0008
    for s in (-1, 1):
        edge[s][0, 0], edge[s][-1, 0] = e, skin.U - e
        low = edge[s][:, 1] < skin.V / 2
        keep = np.array([z < SKIRT + 0.01 for z in skin.at(edge[s])[:, 2]])
        edge[s][keep, 1] = np.where(low[keep], e, skin.V - e)
    outline = turned_(np.vstack([edge[1], edge[-1][::-1]]))
    # The windows.
    holes, frames = [], []
    for s in (-1, 1):
        for k in range(COUNT):
            y = FIRST - PITCH * k
            frames.append((s, y - PANE / 2, PANE, SILL, HEAD))
        if s < 0:
            frames.append((s, -1.215, 0.700, SILL - 0.06, HEAD))
    for s, y, w, z0, z1 in frames:
        holes.append(turned_(side(s, rounded(np.array([(y + w / 2, z0), (y + w / 2, z1), (y - w / 2, z1), (y - w / 2, z0)]), 0.030, arc=3), 0.35)))
    car.add("Body", panel(worked, outline, [Hole(h, depth=0.030, edge=0.004) for h in holes], edge=0.003, depth=0.024, step=0.13, mat="yellow"))
    inner = skin.lifted(Lift(lambda uv: -0.038 + 0 * uv[:, 0]))
    car.add("Inside", panel(inner, offset(outline, -0.004), [Hole(offset(h, 0.006), depth=0.0006, edge=0.0002) for h in holes], edge=0.0002, depth=0.0006, step=0.45, mat="wall").flip(), size=0.6)
    for s, y, w, z0, z1 in frames:
        sash(car, skin, s, y, w, z0, z1)
    # Rivets: both sides of every seam, along the windows' foot and head, round the wheel arches.
    P, N = [], []
    def row(uv):
        P.append(skin.at(uv, 0.0005)); N.append(skin.normal(uv))
    clear = lambda uv: uv[~np.array([any(h[:, 0].min() - 0.01 < u < h[:, 0].max() + 0.01 and h[:, 1].min() - 0.01 < v < h[:, 1].max() + 0.01 for h in holes) for u, v in uv])]
    for y, q in zip(bows, lines):
        v = np.arange(0.05, skin.V - 0.05, 0.058)
        for d in (-0.017, 0.017):
            uv = clear(np.c_[np.full(len(v), q[0, 0] + d), v])
            place = skin.at(uv)
            row(uv[(place[:, 2] > SKIRT + 0.10) & ~((np.hypot(place[:, 1] + BASE, place[:, 2] - 0.515) < 0.66))])
    for s in (-1, 1):
        for z in (HEAD + 0.040, SILL - 0.030):
            y = np.arange(-1.72, BACK + 0.15, -0.058)
            row(side(s, np.c_[y, np.full(len(y), z)], 9.0, False))
    for y, q in zip(bows, lines):
        v = np.linspace(0.002, skin.V - 0.002, 110)
        rows = np.stack([skin.at(np.c_[np.full(110, q[0, 0] + d), v], out) for d, out in ((-0.027, -0.001), (-0.026, 0.0022), (0.026, 0.0022), (0.027, -0.001))])
        free = ~((np.abs(rows[1, :, 1] + BASE) < 0.72) & (rows[1, :, 2] < 1.16))
        k = np.flatnonzero(free)
        for run_ in np.split(k, np.flatnonzero(np.diff(k) > 1) + 1):
            car.add("Body", outwards(strip(rows[:, run_], mat="yellow")), size=0.5)
    P, N = np.vstack(P), np.vstack(N)
    car.add("Body", rivets(P + 0.002 * unit(N), N))
    return skin, side


def sash(car, skin, s, y, w, z0, z1):
    """A split-sash window: aluminium frame, the upper pane in front of the lower one, each pane a hair out of true."""
    x = float(np.abs(skin.at(skin.drop(np.array([(s * 3.0, y, z0), (s * 3.0, y, z1)]), direction=(-s, 0, 0)))[:, 0]).mean()) - 0.012
    h, m = z1 - z0, (z0 + z1) / 2
    f = frame((s * x, y, m), out=(s, 0, 0.018), up=(0, 0, 1))
    car.add("Body", plate(box2(w - 0.004, h - 0.004, 0.028, 3), 0.026, 0.003, holes=[Hole(box2(w - 0.052, h - 0.052, 0.016, 2), depth=0.026, edge=0.002)], step=0.30, mat="sash").at(f), size=0.4)
    car.add("Body", tilted((w - 0.050, 0.026, 0.020), shifted(f, y=0.012, z=-0.012), 0.003, "sash") + tilted((w - 0.050, 0.014, 0.012), shifted(f, y=h / 2 - 0.040, z=-0.012), 0.002, "sash"), size=0.4)
    r = np.random.default_rng(int(abs(y) * 100) + (7 if s > 0 else 0))
    for dy, dz, hh in ((h / 4 + 0.004, -0.008, h / 2 - 0.036), (-h / 4 + 0.004, -0.020, h / 2 - 0.036)):
        g = shifted(f, y=dy, z=dz, nod=float(r.normal(0, 0.35)), yaw=float(r.normal(0, 0.35)))
        car.add("Glass", sheet2(box2(w - 0.050, hh), mat="glass").at(g), size=9.0)


CROWN = 0.040                                                      # how far the front stands out in its middle


def crowned(g):
    """The front is bent a little from side to side: a flat sheet of that size would mirror the sun, or the moon, all at once."""
    return g.map(lambda P: P + np.c_[np.zeros(len(P)), CROWN * (1 - np.clip(P[:, 0] / 1.134, -1, 1) ** 2), np.zeros(len(P))])


def face(car, skin):
    """The front: windscreen in two panes, the header with its sign and lamps; under it the wall beside the bonnet, and the cowl."""
    up = np.array([0, -0.10, 1.0])
    f = frame((0, FRONT, 1.80), out=(0, 1.0, 0.10), up=up)
    k = math.hypot(1, 0.10)
    edge = skin.at(np.c_[np.full(400, 0.001), np.linspace(0, skin.V, 400)])
    o = edge[edge[:, 2] > 1.80]
    o = o[np.argsort(-o[:, 0])]
    o = np.vstack([[(o[0, 0], 1.80)], np.c_[o[:, 0], o[:, 2]][::6], [(o[-1, 0], 1.80)]])
    o = np.c_[o[:, 0], (o[:, 1] - 1.80) * k]
    o = o[::-1] if area2(o) < 0 else o
    screens = [Hole(dense(rounded(np.array([(s * 0.028, 0.055), (s * 1.082, 0.055), (s * 1.070, 0.700), (s * 0.028, 0.700)])[::s], 0.050, arc=4), 0.12, True), depth=0.030, edge=0.005) for s in (-1, 1)]
    car.add("Body", crowned(plate(o, 0.030, 0.004, holes=screens, step=0.12, mat="yellow").at(f)))
    for h in screens:
        q = h.outline
        car.add("Body", crowned(pipe(np.c_[q, np.full(len(q), 0.001)][np.r_[np.arange(len(q)), 0]], 0.011, 6, mat="rubber").at(f)))
        car.add("Glass", crowned(sheet2(offset(q, 0.004), mat="glass").at(shifted(f, z=-0.010))), size=9.0)
    car.write("SCHOOL BUS", 0.190, shifted(f, y=0.860), stretch=0.64)
    for s in (-1, 1):
        x = 0.805 / 1.134
        eight_way(car, shifted(f, x=s * 0.805, y=0.838, z=CROWN * (1 - x * x), yaw=s * math.degrees(math.atan(2 * CROWN * x / 1.134))), s)
        # Wipers, hung from below, parked outwards.
        car.add("Body", crowned(pipe(np.array([(s * 0.36, 0.030, 0.016), (s * 0.62, 0.110, 0.026)]), 0.006, 6, mat="black").at(f) + pipe(dense(np.array([(s * 0.36, 0.115, 0.022), (s * 0.86, 0.108, 0.022)]), 0.1, False), 0.0075, 6, mat="black").at(f)))
        # The wall beside the bonnet, down to the wing.
        w = np.array([(s * 0.900, 1.230), (s * 1.134, 1.230), (s * 1.134, 1.803), (s * 0.900, 1.803)])[::s]
        car.add("Body", crowned(plate(w, 0.030, 0.003, step=0.12, mat="yellow").at(frame((0, FRONT, 0), out=(0, 1, 0)))))
        # Behind the wing the body closes towards the wheel.
        q = evenly(spline(np.array([(FRONT + 0.001, 1.345), (-0.480, 1.330), (-0.640, 1.235), (-0.760, 1.060), (-0.812, 0.860), (-0.822, SKIRT)]), 0.03), 0.06)
        car.add("Body", facing(strip(np.stack([np.c_[np.full(len(q), s * x), q] for x in (1.212, 0.86)]), mat="yellow"), (s * 1.0, 0.2, 0.7)))
    # The cowl between bonnet and windscreen.
    t = np.linspace(-1, 1, 21)
    crown = 0.044 * (1 - t * t)
    car.add("Body", facing(strip(np.stack([np.c_[0.966 * t, np.full(21, COWL - 0.006), 1.720 + crown], np.c_[0.985 * t, np.full(21, FRONT + 0.05), 1.772 + 0.8 * crown], np.c_[1.0 * t, np.full(21, FRONT - 0.002), 1.800 + 0.6 * crown]]), mat="yellow"), (0, 1, 9)))
    for s in (-1, 1):
        ends = np.array([(s * 0.966, COWL - 0.006, 1.7205), (s * 0.985, FRONT + 0.05, 1.7725), (s * 1.000, FRONT - 0.002, 1.8005)])
        car.add("Body", facing(strip(np.stack([np.c_[ends[:, :2], np.full(3, 1.20)], np.c_[ends[:, :2], np.full(3, 1.45)], ends]), mat="yellow"), (s * 5.0, -0.3, 1.5)))
    # Clearance lamps: three in the middle over the sign, one at each corner.
    for x, y in ((-0.17, -0.60), (0.0, -0.60), (0.17, -0.60), (-0.93, -0.70), (0.93, -0.70)):
        u, v = skin.find((x, y, 3.05 if abs(x) < 0.5 else 2.97))
        n = skin.normal(np.array([[u, v]]))[0]
        car.add("Body", marker(frame(skin.at(np.array([[u, v]]))[0], out=n, up=(1, 0, 0)), 0.100, 0.050, 0.036), size=0.3)


def rear(car, skin):
    """The rear wall: emergency door with its windows, side windows, lamps, sign, bumper, plate."""
    f = frame((0, BACK, 0), out=(0, -1, 0), up=(0, 0, 1))
    edge = skin.at(np.c_[np.full(400, skin.U - 0.001), np.linspace(0, skin.V, 400)])
    o = np.c_[-edge[:, 0], edge[:, 2]]
    o = o[np.argsort(o[:, 0])] if False else o
    o = np.vstack([o[::6], o[-1:]])
    o = o[::-1] if area2(o) < 0 else o
    glass = [rounded(np.array([(s * 0.520, 1.930), (s * 1.050, 1.930), (s * 1.040, 2.470), (s * 0.520, 2.470)])[::s], 0.060, arc=4) for s in (-1, 1)]
    door = [box2(0.800, 0.560, 0.060, 4) + (0, 2.200), box2(0.780, 0.420, 0.060, 4) + (0, 1.330)]
    panes = glass + door
    seam = box2(0.940, 1.780, 0.040, 4) + (0, 1.680)
    car.add("Body", plate(o, 0.030, 0.003, holes=[Hole(q, depth=0.030, edge=0.004) for q in panes], step=0.13, mat="yellow").at(f))
    car.add("Body", pipe(np.c_[seam, np.full(len(seam), -0.0015)][np.r_[np.arange(len(seam)), 0]], 0.0045, 5, mat="dark").at(f))
    for q in panes:
        car.add("Body", pipe(np.c_[q, np.zeros(len(q))][np.r_[np.arange(len(q)), 0]], 0.0125, 6, mat="rubber").at(f))
        car.add("Glass", sheet2(offset(q, 0.004), mat="glass").at(shifted(f, z=-0.012)), size=9.0)
    inner = [offset(q, 0.004) for q in panes]
    car.add("Inside", sheet2(offset(o, 0.03), holes=inner, mat="wall").flip().at(shifted(f, z=-0.034)), size=0.6)
    say_ = lambda words, size, x, z, **k: car.write(words, size, shifted(f, x=x, y=z), **k)
    say_("SCHOOL BUS", 0.190, 0.0, 2.735, stretch=0.64)
    say_("STOP ON SIGNAL", 0.070, 0.0, 1.855)
    say_("EMERGENCY DOOR", 0.040, 0.0, 2.540)
    say_("14", 0.130, 0.800, 1.340)
    for s in (-1, 1):
        eight_way(car, shifted(f, x=s * 0.800, y=2.715), s)
        for x, z, r, lens in ((0.940, 1.640, 0.089, "red_lens"), (0.730, 1.640, 0.089, "amber_lens"), (0.960, 1.080, 0.050, "red_lens"), (0.800, 1.080, 0.050, "legend")):
            car.add("Body", round_lamp(shifted(f, x=s * x, y=z), r, lens=lens, ring="chrome" if r > 0.06 else "black", proud=0.020))
        car.add("Body", lathe(np.array([(0.040, 0.0), (0.038, 0.006), (0.0005, 0.007)]), sides=24, mat="red_mark").at(shifted(f, x=s * 1.030, y=1.340)))
        # The rub rails come round the corners and stop at the door.
        for z in RAILS[:3]:
            car.add("Body", rail(np.array([(s * 1.110, z, 0.0), (s * 0.495, z, 0.0)][::s]), up=(0, 0, 1)).at(f), size=0.5)
        car.socket("LampTailL" if s < 0 else "LampTailR", (s * 0.940, BACK - 0.02, 1.640))
    for x in (-0.17, 0.0, 0.17, -0.93, 0.93):
        u, v = skin.find((x, BACK + (0.13 if abs(x) < 0.5 else 0.20), 3.05 if abs(x) < 0.5 else 2.97))
        n = skin.normal(np.array([[u, v]]))[0]
        car.add("Body", marker(frame(skin.at(np.array([[u, v]]))[0], out=n, up=(1, 0, 0)), 0.100, 0.050, 0.036, "red_mark"), size=0.3)
    # Handle and hinges of the emergency door, the bumper, the plate.
    car.add("Body", block(0.150, 0.030, 0.030, corner=0.010, edge=0.006, step=0.08, mat="black").at(shifted(f, x=-0.330, y=1.760)))
    for z in (1.02, 1.80, 2.36):
        car.add("Body", block(0.060, 0.110, 0.012, corner=0.008, edge=0.003, step=0.08, mat="yellow").at(shifted(f, x=0.470, y=z)))
    plan = rounded(np.array([(-1.225, BACK + 0.32), (-1.225, BACK - 0.105), (1.225, BACK - 0.105), (1.225, BACK + 0.32)]), [0, 0.09, 0.09, 0], closed=False, arc=5)
    path = np.c_[dense(plan, 0.2), np.full(len(dense(plan, 0.2)), 0.660)]
    c = np.array([(0.0, -0.125), (0.012, -0.112), (0.012, -0.045), (0.004, -0.035), (0.004, 0.035), (0.012, 0.045), (0.012, 0.112), (0.0, 0.125), (-0.060, 0.125), (-0.060, -0.125)])
    car.add("Body", facing_out(sweep(path, c, mat="rail")), size=0.15)
    car.add("Body", box((-1.19, BACK - 0.10, 0.775), (1.19, BACK + 0.04, 0.785), 0.002, "tread"), size=0.4)
    plate_at(car, shifted(f, x=0.0, y=0.905, z=0.004))
    car.add("Body", box((-0.12, BACK - 0.030, 0.990), (0.12, BACK, 1.010), 0.004, "black"))


def rail(path, up=(0, 0, 1), w=0.076):
    """A rub rail: a pressed band with two ribs."""
    t = 0.014
    o = np.array([(-w / 2, 0.0), (w / 2, 0.0), (w / 2, 0.004), (w * 0.38, t), (w * 0.14, t), (w * 0.07, 0.004), (-w * 0.07, 0.004), (-w * 0.14, t), (-w * 0.38, t), (-w / 2, 0.004)])
    p = np.asarray(path, float)
    # The band stands on the plane z = 0 of a frame: x along, y up the wall.
    d = unit(p[1] - p[0])
    n = np.array([0, 0, 1.0])
    y = np.cross(n, d)
    L = float(np.linalg.norm(p[1] - p[0]))
    count = max(2, int(L / 0.4) + 1)
    rows = np.stack([p[0] + d * s + y[None] * o[:, :1] + n[None] * o[:, 1:] for s in np.linspace(0, L, count)])
    rows = np.concatenate([rows, rows[:, :1]], 1)
    g = strip(rows, mat="rail")
    ends = [Geo(r[:-1], [(0, i, i + 1) for i in range(1, len(o) - 1)], r[:-1, :2], mat="rail") for r in (rows[0], rows[-1])]
    return facing_out(g) + facing(ends[0], p[0] - d * 5) + facing(ends[1], p[1] + d * 5)


def sides(car, skin, side):
    """Rub rails, lettering, entrance door, stop arm, reflectors, the wheel arches' rubber, steps."""
    for s in (-1, 1):
        for z in RAILS:
            x = float(abs(skin.at(skin.drop(np.array([(s * 3.0, -4.0, z)]), direction=(-s, 0, 0)))[0, 0]))
            start = DOOR[1] - 0.03 if s > 0 else (-0.55 if z > 1.35 else -0.86)
            spans = [(start, BACK + 0.10)] if z > 1.2 else [(start, -BASE + 0.70), (-BASE - 0.70, BACK + 0.10)]
            for a, b in spans:
                f = frame((s * (x - 0.001), (a + b) / 2, z), out=(s, 0, 0), up=(0, 0, 1))
                L = abs(a - b) / 2
                car.add("Body", rail(np.array([(-L, 0, 0), (L, 0, 0)])).at(f), size=0.5)
        way = (-s, 0, 0)
        say_ = lambda words, size, y, z, **k: car.write(words, size, frame((s * 1.20, y, z), out=(s, 0, 0), up=(0, 0, 1)), reach=0.20, **k)
        say_(DISTRICT, 0.128, -5.45, 1.686, stretch=1.06)
        say_("14", 0.150, -2.25 if s > 0 else -2.60, 1.686)
        say_("14", 0.150, -9.20, 2.800)
        say_("EMERGENCY EXIT", 0.034, FIRST - PITCH * 5 - PANE / 2, HEAD + 0.075)
        # Marker lamps and reflectors along the side.
        for y, z, lens in ((-0.98 if s < 0 else -1.80, 1.02, "amber"), (-4.55, 1.02, "amber"), (BACK + 0.30, 1.02, "red_mark"), (-1.05, 2.90, "amber"), (BACK + 0.25, 2.90, "red_mark")):
            uv = skin.drop(np.array([(s * 3.0, y, z)]), direction=way)
            car.add("Body", marker(frame(skin.at(uv)[0], out=skin.normal(uv)[0], up=(0, 0, 1)), 0.092, 0.042, 0.026, lens), size=0.3)
        # The rear wheel's arch in rubber.
        a = np.radians(np.linspace(6, 174, 33))
        path = np.stack([np.full(33, s * 1.216), -BASE + 0.632 * np.cos(a), 0.515 + 0.622 * np.sin(a)], 1)
        car.add("Body", pipe(path, 0.020, 8, mat="rubber"))
        car.add("Body", facing(strip(np.stack([np.c_[np.full(33, s * x), path[:, 1:]] for x in (1.21, 0.62)]), mat="dark"), (s * 0.9, -BASE, 0.5)), size=0.3)
        car.add("Body", facing(strip(np.array([[(s * 0.62, -BASE - 0.63, 0.55), (s * 0.62, -BASE + 0.63, 0.55)], [(s * 0.62, -BASE - 0.63, 1.12), (s * 0.62, -BASE + 0.63, 1.12)]]), mat="dark"), (s * 3, -BASE, 0.8)), size=0.3)
        car.add("Body", flap(*sorted((s * 0.62, s * 1.20)), -BASE - 0.700, 0.260, 0.760))
        # Hatches in the skirt.
        if s < 0:
            for y in (-3.55,):
                q = frame((-1.2205, y, 0.905), out=(-1, 0, 0), up=(0, 0, 1))
                car.add("Body", plate(box2(0.560, 0.330, 0.02, 3), 0.004, 0.002, step=0.14, mat="yellow").at(shifted(q, z=0.0045)) + block(0.05, 0.02, 0.008, corner=0.004, edge=0.002, step=0.05, mat="steel").at(shifted(q, y=0.12, z=0.005)))
    door(car)
    stop_arm(car)


def door(car):
    """The entrance: two leaves in a black frame, each with a tall window over a low one, and the step below the skirt."""
    y0, y1, z0, z1 = DOOR[0], DOOR[1], 0.355, HEAD
    mid, x = (y0 + y1) / 2, 1.196
    f = lambda y: frame((x, y, (z0 + z1) / 2), out=(1, 0, 0), up=(0, 0, 1))
    h, w = z1 - z0 - 0.020, (y0 - y1) / 2 - 0.012
    for y in ((y0 + mid) / 2, (y1 + mid) / 2):
        upper, lower = box2(w - 0.110, 0.660, 0.090, 4) + (0, h / 2 - 0.420), box2(w - 0.110, 1.150, 0.090, 4) + (0, -h / 2 + 0.720)
        car.add("Body", plate(box2(w, h, 0.018, 3), 0.030, 0.004, holes=[Hole(q, depth=0.030, edge=0.004) for q in (upper, lower)], step=0.14, mat="yellow").at(f(y)))
        for q in (upper, lower):
            car.add("Body", pipe(np.c_[q, np.zeros(len(q))][np.r_[np.arange(len(q)), 0]], 0.009, 6, mat="rubber").at(f(y)))
            car.add("Glass", sheet2(offset(q, 0.003), mat="glass").at(shifted(f(y), z=-0.012, yaw=0.3 if y > mid else -0.4)), size=9.0)
        car.add("Inside", sheet2(box2(w, h), holes=[upper, lower], mat="wall").flip().at(shifted(f(y), z=-0.032)), size=0.7)
    car.add("Body", box((x - 0.02, mid - 0.012, z0 + 0.01), (x + 0.012, mid + 0.012, z1 - 0.01), 0.005, "rubber"), size=0.4)
    # Posts below the skirt, the sill with its tread, the corner behind the door, the well.
    for y in (y0 + 0.028, y1 - 0.028):
        car.add("Body", box((1.10, y - 0.026, 0.330), (1.214, y + 0.026, SKIRT + 0.02), 0.006, "yellow"))
    car.add("Body", box((0.80, y1 - 0.05, 0.322), (1.218, y0 + 0.05, 0.352), 0.004, "polished"))
    gusset = np.array([(y1 - 0.050, 0.330), (y1 - 0.050, SKIRT + 0.01), (y1 - 0.360, SKIRT + 0.01)])
    car.add("Body", plate(gusset[::-1] if area2(gusset) < 0 else gusset, 0.012, 0.002, step=0.14, mat="yellow").at(frame((1.212, 0, 0), out=(1, 0, 0), up=(0, 0, 1))))
    for a, b in (((0.62, y1 - 0.03, 0.340), (0.63, y0 + 0.03, 1.09)), ((0.62, y1 - 0.045, 0.340), (1.18, y1 - 0.030, 1.09)), ((0.62, y1, 0.700), (0.92, y0, 0.715))):
        car.add("Inside", box(a, b, 0.003, "wall" if b[2] > 1 else "mat"), size=0.5)
    car.add("Body", box((0.62, y0 + 0.030, 0.340), (1.18, y0 + 0.045, 1.13), 0.003, "frame"), size=0.5)
    # A grab rail inside, and the first-aid mirror's bracket is left out: nobody sees it.
    car.add("Inside", pipe(bent(np.array([(1.10, y1 + 0.06, 0.75), (1.02, y1 + 0.06, 1.10), (1.02, y1 + 0.06, 1.90)]), 0.08, 3), 0.014, 8, mat="polished"))


def stop_arm(car):
    """The red octagon under the driver's window, folded flat against the side."""
    f = frame((-1.250, -1.830, 1.685), out=(-1, 0, 0), up=(0, 0, 1))
    r = 0.229
    o = lambda k: np.array([(k * r * math.cos(math.radians(22.5 + 45 * i)) / math.cos(math.radians(22.5)), k * r * math.sin(math.radians(22.5 + 45 * i)) / math.cos(math.radians(22.5))) for i in range(8)])
    car.add("Body", plate(o(1.0), 0.010, 0.002, step=0.12, mat="legend").at(f) + plate(o(0.945), 0.004, 0.001, step=0.12, mat="stop").at(shifted(f, z=0.0016)))
    car.write("STOP", 0.150, shifted(f, z=0.0016), "legend", stretch=0.74, reach=0.02)
    for y in (0.172, -0.172):
        car.add("Body", round_lamp(shifted(f, y=y, z=0.002), 0.040, lens="warning", ring="black", proud=0.012))
    car.add("Body", box((-1.262, -1.590, 1.560), (-1.221, -1.500, 1.810), 0.008, "black") + box((-1.2475, -1.720, 1.600), (-1.2320, -1.580, 1.625), 0.004, "black") + box((-1.2475, -1.720, 1.745), (-1.2320, -1.580, 1.770), 0.004, "black"))


def mirrors(car):
    """Flat and round mirrors at the windscreen's corners; the crossing-view pair on the wings, on their tripods."""
    for s in (-1, 1):
        for z, h, tilt in ((2.255, 0.300, 0.0), (1.920, 0.240, 0.10)):
            f = frame((s * 1.420, -0.330, z), out=(-0.12 * s, -1.0, -tilt), up=(0, 0, 1))
            back = loft([[(-0.095, -h / 2, 0), (0.095, -h / 2, 0), (0.095, h / 2, 0), (-0.095, h / 2, 0), (-0.095, -h / 2 + 0.001, 0)], [(-0.080, -h / 2 + 0.018, -0.050), (0.080, -h / 2 + 0.018, -0.050), (0.080, h / 2 - 0.018, -0.050), (-0.080, h / 2 - 0.018, -0.050), (-0.080, -h / 2 + 0.019, -0.050)]],
                        [0.02] * 5, 0.03, toward=(0, 0, 5)) if False else None
            car.add("Body", plate(box2(0.196, h, 0.030, 4), 0.045, 0.012, step=0.12, mat="black").at(f) + sheet2(box2(0.172, h - 0.024, 0.020, 3), mat="mirror").at(shifted(f, z=0.0010)), size=0.4)
        arm = bent(np.array([(s * 1.190, -0.470, 2.500), (s * 1.420, -0.300, 2.480), (s * 1.420, -0.290, 1.720), (s * 1.190, -0.400, 1.690)]), 0.05, 4)
        car.add("Body", pipe(arm, 0.011, 8, mat="black"), size=0.4)
        # The crossing-view mirror: a deep black bowl with a strongly curved glass, so that the driver sees the ground before the bumper.
        c = np.array([s * 0.930, 0.480, 2.010])
        f = frame(c, out=(-0.28 * s, -1.0, -0.12), up=(0, 0, 1))
        bowl = lathe(np.array([(0.0005, -0.105), (0.060, -0.098), (0.108, -0.066), (0.132, -0.020), (0.136, 0.0), (0.131, 0.006)]), sides=32, mat="black")
        glass = lathe(np.array([(0.131, 0.004), (0.105, 0.030), (0.060, 0.050), (0.0005, 0.058)]), sides=32, mat="mirror")
        squash = np.array([1.0, 1.28, 1.0])
        car.add("Body", facing_out(bowl.like(P=bowl.P * squash)).at(f) + facing(glass.like(P=glass.P * squash), (0, 0, 50.0)).at(f), size=0.3)
        for foot in ((s * 0.880, 0.640, 1.668), (s * 0.880, 0.250, 1.690), (s * 0.965, 0.470, 1.560)):
            car.add("Body", pipe(np.array([foot, c + (0, 0.050, -0.055)]), 0.0085, 6, mat="black") + tilted((0.045, 0.045, 0.006), frame(foot, out=(0, 0, 1) if foot[2] > 1.6 else (s, 0, 0), up=(0, 1, 0)), 0.002, "black"), size=0.4)


def inside(car, skin):
    """What one sees through the windows: floor, ribs, seats, ceiling, the driver's place."""
    car.add("Inside", box((-1.17, BACK + 0.04, FLOOR - 0.03), (1.17, FRONT - 0.62, FLOOR), 0.002, "mat", 0.6) + box((-1.17, FRONT - 0.64, FLOOR - 0.03), (0.60, FRONT - 0.05, FLOOR), 0.002, "mat", 0.6), size=0.9)
    # A pupils' bench: cushion on a steel frame, a high padded back rounded at the top.
    back = rounded(np.array([(-0.495, 0.0), (0.495, 0.0), (0.495, 0.640), (-0.495, 0.640)]), [0.02, 0.02, 0.13, 0.13], arc=3)
    seat = taper(back, offset(back, 0.030), 0.055, edge=0.020, arc=1, mat="seat")
    rest = seat + seat.turn(180, (0, 1, 0))
    for k in range(COUNT):
        for s in (-1, 1):
            if s < 0 and k == 0:
                continue
            y = -2.32 - 0.700 * k
            x = s * 0.660
            f = frame((x, y, FLOOR + 0.40), out=(0, 1, 0.16), up=(0, -0.16, 1))
            car.add("Inside", rest.at(f) + box((x - 0.49, y + 0.05, FLOOR + 0.30), (x + 0.49, y + 0.42, FLOOR + 0.43), 0.035, "seat", 0.5), size=0.6)
            car.add("Inside", box((x - s * 0.44 - 0.012, y + 0.05, FLOOR), (x - s * 0.44 + 0.012, y + 0.38, FLOOR + 0.31), 0.003, "black", 0.5), size=0.6)
    # Barriers behind the driver and the entrance, the driver's seat, dash, wheel, the inside mirror, the bows of the roof.
    for x0, x1 in ((-1.15, -0.20), (0.25, 1.15)):
        car.add("Inside", box((x0, -1.800, FLOOR + 0.12), (x1, -1.765, FLOOR + 0.92), 0.015, "seat", 0.4), size=0.6)
    drivers_place(car)
    for k in range(COUNT + 1):
        y = FIRST + 0.040 - PITCH * k
        v = np.linspace(0.02, skin.V - 0.02, 90)
        u = skin.find((0.0, y, 3.07))[0]
        q = skin.at(np.c_[np.full(90, u), v], -0.048)
        q = q[q[:, 2] > HEAD - 0.02]
        car.add("Inside", facing(strip(np.stack([q + (0, 0.022, 0), q - (0, 0.022, 0)]), mat="wall"), (0, y, 1.6)), size=0.6)


def drivers_place(car):
    """Seat, dash, wheel, the inside mirror."""
    car.add("Inside", box((-0.72, -1.46, FLOOR + 0.36), (-0.24, -0.98, FLOOR + 0.50), 0.05, "seat", 0.3) + tilted((0.48, 0.72, 0.12), frame((-0.48, -1.500, FLOOR + 0.84), out=(0, 1, 0.14), up=(0, -0.14, 1)), 0.05, "seat") + box((-0.60, -1.36, FLOOR), (-0.36, -1.08, FLOOR + 0.37), 0.02, "black", 0.4), size=0.4)
    car.add("Inside", box((-1.12, -0.66, 1.42), (1.00, -0.40, 1.80), 0.05, "black", 0.3) + box((-0.92, -0.72, 1.55), (-0.14, -0.64, 1.86), 0.03, "black", 0.3), size=0.4)
    f = frame((-0.48, -0.830, 1.840), out=(0, -0.50, 0.866), up=(0, 0.866, 0.50))
    ring = np.stack([0.240 * np.cos(np.linspace(0, 2 * np.pi, 41)), 0.240 * np.sin(np.linspace(0, 2 * np.pi, 41)), np.zeros(41)], 1)
    car.add("Inside", (pipe(ring, 0.0125, 8, mat="black") + box((-0.232, -0.018, -0.02), (0.232, 0.018, -0.008), 0.004, "black") + box((-0.018, -0.232, -0.02), (0.018, 0.0, -0.008), 0.004, "black") + pipe(np.array([(0, 0, -0.02), (0, 0, -0.55)]), 0.032, 10, mat="black")).at(f), size=0.3)
    car.add("Inside", tilted((0.76, 0.15, 0.02), frame((0.0, -0.62, 2.56), out=(0, -1, -0.25)), 0.008, "mirror"), size=0.5)


def at_the_wheel(car):
    """The driver."""
    from heavy_driver import look as new_look, seat_him
    new_look("work shirt", "matt", (0.390, 0.345, 0.265), 0.92, dust=0.1)
    seat_him(car, "bus_man", (-0.48, -0.830, 1.840), (0, -0.50, 0.866), 0.240, (-0.48, -1.27, 2.38), "seat", "work shirt", ((0.020, 0.028, 0.060), (0.020, 0.028, 0.060)), hair=(0.62, 0.98, 1.35), fine=1, lap=False)


SHOTS = {"q": ((6.6, 5.6, 1.9), (-0.1, -3.2, 1.45), 32), "rear": ((-5.0, -15.4, 2.0), (0.1, -6.2, 1.45), 32), "side": ((17.0, -4.4, 1.6), (0, -4.4, 1.55), 26), "left": ((-7.5, 4.6, 1.8), (0, -3.6, 1.45), 34), "front": ((0.0, 7.8, 1.8), (0, 0, 1.55), 28),
         "back": ((0.0, -17.6, 1.9), (0, -9.7, 1.60), 26), "near": ((3.8, 2.0, 2.1), (0.4, -0.9, 1.85), 40), "through": ((3.6, -4.4, 2.2), (0, -5.4, 2.0), 45),
         "arm": ((-4.6, 1.3, 2.1), (-0.9, -0.9, 1.65), 40)}

if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    bpy.ops.wm.read_factory_settings(use_empty=True)
    car = Vehicle("bus", 0.925, BACK - 0.115, seed=6)
    plate_picture(car, "SCH 1407", seed=9)
    front_end(car, "yellow", grille_mat="white", bumper="rail")
    chassis(car, BASE, rear=BACK + 0.10, members=(-2.4, -3.8, -8.2))
    wheels(car, BASE, lambda rear_: disc_wheel(rear_, mat="wheel"))
    skin, side = shell(car)
    face(car, skin), rear(car, skin), sides(car, skin, side), mirrors(car), inside(car, skin), at_the_wheel(car)
    car.finish(samples=0 if "quick" in args else 5)
    views(car, {k: SHOTS[k] for k in args if k in SHOTS}, samples=16)
