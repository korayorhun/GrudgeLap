"""The traffic's truck: a two-axle tipper of the 1980s, as stood in the 1989 original (orange bonnet and cab, red body): blender --background --factory-startup --python heavy_truck.py -- [view names | quick]

Sizes: wheelbase 4.47 m (176 in), bumper to back of cab 2.62 m, cab 2.02 m wide, twin rear tyres 2.42 m over all, a 12 ft body 2.14 m wide inside, 6.6 m from bumper to tailgate. They are those of
the medium trucks every county had; the shapes were judged by photographs, nothing was taken over from any model. No maker's badge."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from heavy_lib import *  # noqa: E402,F403

BASE = 4.47
FRONT, BACK = -2.02, -5.68                                        # the tipper body's ends
FLOOR, TOP, IN = 1.385, 2.205, 1.068

look("cab", "paint", (0.680, 0.235, 0.006), 0.36, fade=0.24, chips=0.25, rust=0.08, dust=0.8)
look("body", "worn", (0.360, 0.022, 0.012), 0.64, fade=0.55, chips=0.9, rust=0.45, dust=1.3)                # the tipper's red, dented and scraped
look("inside", "metal", (0.20, 0.17, 0.14), 0.55, rust=0.8, dust=2.0)                                       # a floor polished by gravel
look("gravel", "matt", (0.215, 0.190, 0.160), 0.95, dust=0.6)


def cab(car):
    low = [(0.915, 0.800), (0.985, 0.980), (1.010, 1.250), (1.000, 1.470), (0.986, 1.592)]
    top = [(0.966, 1.618), (0.934, 1.728), (0.800, 2.166), (0.700, 2.236), (0.0, 2.290)]

    def section(y_low, y_top, inset=0.0):
        q = [(x - inset, y_low, z + (inset if k == 0 else 0)) for k, (x, z) in enumerate(low)] + [(x - inset if x else 0.0, y, z - inset * (z > 2.0)) for (x, z), y in zip(top, y_top)]
        return [(-x, y, z) for x, y, z in q] + q[-2::-1]
    cage = [section(COWL, (COWL, -0.335, -0.845, -0.825, -0.755)), section(-0.56, (-0.56, -0.64, -1.05, -1.04, -1.01)), section(-1.10, (-1.10, -1.12, -1.30, -1.30, -1.30)), section(-1.655, [-1.655] * 5),
            section(-1.703, [-1.703] * 5, 0.014), section(-1.722, [-1.722] * 5, 0.050)]
    half = [0, 0.16, 0.40, 0.30, 0.016, 0.016, 0.50, 0.055, 0.20, 3.0]
    skin = loft(cage, half + half[-2::-1], 0.03, toward=(0, -1.0, 9.0))
    side = lambda s, q: skin.drop(np.array([(s * 3.0, y, z) for y, z in dense(np.array(q, float), 0.05, True)]), direction=(-s, 0, 0))
    turned_ = lambda o: o if area2(o) > 0 else o[::-1]
    door = rounded(np.array([(-0.738, 0.872), (-0.733, 0.915), (-0.632, 1.112), (-0.533, 1.168), (-0.530, 1.640), (-0.905, 2.122), (-0.978, 2.160), (-1.560, 2.172), (-1.606, 2.120), (-1.612, 1.020), (-1.500, 0.872)]),
                   [0.01, 0.05, 0.08, 0.02, 0.05, 0.05, 0.05, 0.05, 0.05, 0.12, 0.05], arc=3)
    pane = rounded(np.array([(-0.606, 1.655), (-0.950, 2.096), (-1.537, 2.108), (-1.556, 1.655)]), 0.032, arc=3)
    holes, sill = [], groove(np.array([(0, 0), (0.001, 0)]), 0.0, 0.002)
    crease = [groove(skin.drop(np.array([(s * 3.0, y, 1.400) for y in np.linspace(-0.25, -1.66, 40)]), direction=(-s, 0, 0)), 0.006, 0.010) for s in (-1, 1)]
    worked = skin.lifted(*crease, wave(0.0012, 0.4, 3))
    for s in (-1, 1):
        o, w = turned_(side(s, door)), turned_(side(s, pane))
        holes.append(offset(o, 0.0035))
        car.add("Body", panel(worked, o, [Hole(w, depth=0.035, edge=0.005)], edge=0.004, depth=0.030, step=0.085, mat="cab"), size=0.05)
        sunk = skin.lifted(Lift(lambda uv: -0.016 + 0 * uv[:, 0]))
        car.add("Glass", panel(sunk, offset(w, 0.003), edge=0.0006, depth=0.001, step=0.4, mat="glass"), size=2.0)
        rubber = skin.at(w, -0.006)
        car.add("Body", pipe(np.vstack([rubber, rubber[:1]]), 0.0075, 6, mat="rubber"))
        a, b = skin.at(skin.drop(np.array([(s * 3.0, -0.905, 1.660), (s * 3.0, -0.950, 2.090)]), direction=(-s, 0, 0)), -0.009)
        car.add("Body", pipe(np.array([a, b]), 0.0095, 6, mat="black"))
        # Handle, lock, the mirror's feet, the unit's number.
        h = skin.drop(np.array([(s * 3.0, -1.49, 1.535)]), direction=(-s, 0, 0))[0]
        f = skin.frame(*h)
        car.add("Body", block(0.125, 0.024, 0.026, corner=0.010, edge=0.006, step=0.05, mat="chrome").at(f) + block(0.150, 0.040, 0.004, corner=0.012, edge=0.002, step=0.05, mat="chrome").at(f))
        n = skin.at(skin.drop(np.array([(s * 3.0, -1.10, 1.215)]), direction=(-s, 0, 0)))[0]
        car.write("27", 0.150, frame(n, out=(s, 0, 0), up=(0, 0, 1)), "legend")
        m = coast_mirror((0.91, -0.74), (1.335, -0.690, 1.850), arms=(2.075, 1.560)) + spot_mirror((1.335, -0.680, 1.510)) + pipe(np.array([(1.335, -0.670, 1.510), (1.335, -0.660, 1.605)]), 0.007, 6, mat="polished")
        car.add("Body", m if s > 0 else m.mirror(0))
    # The shell stops at the wheel's arch, under the wing.
    notch = {}
    for s in (-1, 1):
        q = evenly(spline(np.array([(COWL - 0.004, 1.225), (-0.340, 1.200), (-0.500, 1.130), (-0.600, 1.078), (-0.680, 0.960), (-0.712, 0.812)]), 0.02), 0.05)
        notch[s] = skin.drop(np.array([(s * 3.0, y, z) for y, z in q]), direction=(-s, 0, 0))
    e = 0.0006
    across = notch[1][:, 1].mean() > skin.V / 2                                # which side v starts on
    first, last = (notch[-1], notch[1]) if across else (notch[1], notch[-1])
    first, last = np.vstack([(e, first[0, 1]), first[1:-1], (first[-1, 0], e)]), np.vstack([(e, last[0, 1]), last[1:-1], (last[-1, 0], skin.V - e)])
    whole = np.vstack([first[::-1], last, [(skin.U - e, skin.V - e), (skin.U - e, e)]])
    car.add("Body", panel(worked, turned_(whole), holes, edge=0.004, depth=0.030, step=0.085, mat="cab"), size=0.05)
    # The screen: glass between a lower and an upper curve, the painted frame round it, rubber, wipers, the louvres before it.
    t = np.linspace(-1, 1, 25)
    under = np.stack([0.885 * t, -0.352 + 0.112 * (1 - t * t), 1.744 + 0.014 * (1 - t * t)], 1)
    over = np.stack([0.738 * t, -0.828 + 0.082 * (1 - t * t), 2.160 + 0.072 * (1 - t * t)], 1)
    glass = Surface(np.stack([under + (over - under) * k + np.array([0, 0.022 * math.sin(math.pi * k), 0.014 * math.sin(math.pi * k)]) for k in np.linspace(0, 1, 9)], 1))
    pane = glass.sheet(0.25, "glass")
    car.add("Glass", facing(pane, (0, 6, 3)), size=2.0)
    left = np.stack([under[0] + (over[0] - under[0]) * k + np.array([0, 0.022, 0.014]) * math.sin(math.pi * k) for k in np.linspace(0, 1, 14)])
    ring = np.vstack([left, over[1:-1], (left * (-1, 1, 1))[::-1]])
    v5 = skin.find((-0.934, -0.335, 1.728))[1]
    edge = skin.at(np.stack([np.full(90, 0.001), np.linspace(v5, skin.V - v5, 90)], 1))
    along_ = lambda q, n: np.stack([np.interp(np.linspace(0, 1, n), lengths(q) / lengths(q)[-1], q[:, k]) for k in range(3)], 1)
    a, b = along_(ring, 80), along_(edge, 80)
    lift = b + (a - b) * 0.35 + np.array([0, 0.016, 0.010])
    car.add("Body", facing(strip(np.stack([a - (0, 0.012, 0.008), a, lift, b]), mat="cab"), (0, 6, 4)), size=0.05)
    car.add("Body", pipe(np.vstack([ring, under[::-1][1:]]) + (0, 0.004, 0.003), 0.011, 8, mat="rubber"))
    cowl = np.stack([np.stack([0.955 * t, np.full(25, COWL + 0.03), 1.700 + 0.030 * (1 - t * t)], 1), np.stack([0.950 * t, np.full(25, COWL - 0.02), 1.716 + 0.026 * (1 - t * t)], 1), under + (0, 0.004, -0.004)])
    car.add("Body", facing(strip(cowl, mat="black"), (0, 3, 9)), size=0.08)
    # The corner between the bonnet's end and the pillar's foot: without its sheet one looks into the engine.
    for s in (-1, 1):
        corner = np.array([(s * 0.9660, COWL + 0.003, 1.600), (s * 0.9660, COWL + 0.003, 1.7165), (s * 0.9590, COWL - 0.030, 1.7220), (s * 0.9335, -0.3380, 1.7290)])
        car.add("Body", facing(Geo(corner, [(0, 1, 2), (0, 2, 3)], corner[:, 1:], mat="cab"), (s * 5.0, 0.0, 1.0)), size=0.03)
    for s, reach in ((-1, 0.50), (1, 0.46)):
        foot = np.array([s * 0.10 - 0.28, -0.225, 1.765])
        tip = glass.at(np.array([[glass.U * (0.5 + 0.235 * s - 0.03), glass.V * 0.10]]), 0.016)[0]
        a, b = glass.at(np.array([[glass.U * (0.5 + 0.235 * s - 0.17), glass.V * 0.045], [glass.U * (0.5 + 0.235 * s + 0.13), glass.V * 0.13]]), 0.010)
        car.add("Body", pipe(np.array([foot, tip]), 0.005, 6, mat="black") + pipe(np.array([a, b]), 0.0065, 6, mat="black"))
    # Five clearance lamps on the roof, the aerial.
    for x in (-0.640, -0.165, 0.0, 0.165, 0.640):
        u, v = skin.find((x, -0.885 if abs(x) < 0.3 else -0.950, 2.27))
        p = skin.at(np.array([[u, v]]))[0]
        car.add("Body", marker(frame(p, out=skin.normal(np.array([[u, v]]))[0], up=(1, 0, 0)), 0.110, 0.060, 0.046), size=0.05)
    car.add("Body", pipe(np.array([(-0.93, -0.36, 1.71), (-0.97, -0.42, 2.62)]), np.array([0.004, 0.0015]), 6, mat="polished"))
    # The back wall with its window.
    f = frame((0, -1.7225, 0), out=(0, -1, 0))
    back = [(x - 0.050, z + (0.050 if k == 0 else 0)) for k, (x, z) in enumerate(low)] + [(x - 0.050 if x else 0.0, z - 0.050) for x, z in top]
    o = np.array(back + [(-x, z) for x, z in back[-2::-1]])
    window = rect(-0.620, 1.770, 0.620, 2.095, 0.045, 4)
    car.add("Body", plate(o, 0.015, 0.002, holes=[Hole(window, depth=0.015, edge=0.003)], step=0.08, mat="cab").at(f), size=0.06)
    car.add("Glass", sheet2(offset(window, 0.004), mat="glass").at(shifted(f, z=-0.008)), size=2.0)
    car.add("Body", pipe(np.c_[window[:, 0], np.full(len(window), -1.722), window[:, 1]][np.r_[np.arange(len(window)), 0]], 0.009, 6, mat="rubber"))
    car.add("Body", box((-0.90, -1.70, 0.790), (0.90, -0.24, 0.830), 0.01, "dark"), size=0.4)


def seats(car):
    """What one sees through the glass: bench, dash, wheel, lining."""
    bench = [(-0.78, 0.0), (-0.78, 0.13), (-0.70, 0.16), (0.70, 0.16), (0.78, 0.13), (0.78, 0.0)]
    car.add("Inside", facing_out(sweep(np.array([(0, -0.98, 1.135), (0, -1.10, 1.155), (0, -1.40, 1.140), (0, -1.52, 1.125)]), np.array(bench), up=(0, 0, 1), mat="vinyl")), size=0.12)
    car.add("Inside", facing_out(sweep(np.array([(0, -1.49, 1.16), (0, -1.53, 1.50), (0, -1.585, 1.74), (0, -1.595, 1.79)]), np.array([(-0.78, -0.02), (0.78, -0.02), (0.78, 0.09), (0.70, 0.12), (-0.70, 0.12), (-0.78, 0.09)]), up=(0, 1, 0), mat="vinyl")), size=0.12)
    dash = loft([[(x, -0.34, 1.735), (x, -0.52, 1.735), (x, -0.62, 1.690), (x, -0.645, 1.560), (x, -0.56, 1.350)] for x in (-0.92, 0, 0.92)], [0, 0.05, 0.05, 0.04, 0], 0.08, toward=(0, -3, 4))
    car.add("Inside", dash.sheet(0.12, "black"), size=0.15)
    f = frame((-0.42, -0.830, 1.640), out=(0, -0.62, 0.78), up=(0, 0.78, 0.62))
    ring = np.stack([0.222 * np.cos(np.linspace(0, 2 * np.pi, 41)), 0.222 * np.sin(np.linspace(0, 2 * np.pi, 41)), np.zeros(41)], 1)
    car.add("Inside", (pipe(ring, 0.0125, 8, mat="black") + Geo.join([box((-0.215, -0.020, -0.02), (0.215, 0.020, -0.008), 0.004, "black")]) + lathe(np.array([(0.055, -0.03), (0.050, 0.0), (0.0005, 0.004)]), sides=20, mat="black")
                       + pipe(np.array([(0, 0, -0.02), (0, 0, -0.42)]), 0.030, 10, mat="black")).at(f), size=0.10)
    car.add("Inside", pipe(np.array([(0.05, -0.90, 0.85), (0.02, -0.95, 1.40)]), 0.011, 8, mat="black") + lathe(np.array([(0.012, -0.03), (0.028, 0.0), (0.020, 0.022), (0.0005, 0.028)]), sides=14, mat="black").at(frame((0.02, -0.95, 1.42), out=(0, 0, 1), up=(0, 1, 0))))
    for s in (-1, 1):
        car.add("Inside", facing(strip(np.array([[(s * 0.925, -0.40, 0.84), (s * 0.925, -1.69, 0.84)], [(s * 0.955, -0.40, 1.40), (s * 0.955, -1.69, 1.40)], [(s * 0.930, -0.40, 1.725), (s * 0.930, -1.69, 1.725)]]), mat="vinyl"), (0, -1.0, 1.3)), size=0.4)
    car.add("Inside", facing(strip(np.array([[(-0.76, y, 2.175), (-0.40, y, 2.225), (0.40, y, 2.225), (0.76, y, 2.175)] for y in (-0.93, -1.68)]), mat="lining"), (0, -1.2, 1.0)))


def at_the_wheel(car):
    """The driver: a man in his fifties on his way back from the pit."""
    from heavy_driver import look as new_look, seat_him
    new_look("denim", "matt", (0.135, 0.190, 0.285), 0.92, dust=0.25)
    seat_him(car, "truck_man", (-0.42, -0.830, 1.640), (0, -0.62, 0.78), 0.222, (-0.42, -1.24, 2.02), "vinyl", "denim", ((0.022, 0.070, 0.036), (0.60, 0.57, 0.48)))


def steps(car):
    """The tank under the right door, steps and battery box under the left one."""
    o = rounded(rect(-0.26, -0.175, 0.26, 0.175), 0.060, arc=4)
    car.add("Body", facing_out(sweep(np.array([(0.765, y, 0.615) for y in (-0.80, -1.10, -1.40, -1.70)]), o, mat="frame")), size=0.08)
    for y in (-0.93, -1.57):
        car.add("Body", facing_out(sweep(np.array([(0.765, y - 0.022, 0.615), (0.765, y + 0.022, 0.615)]), rounded(rect(-0.266, -0.181, 0.266, 0.181), 0.064, arc=4), mat="steel")), size=0.12)
    car.add("Body", lathe(np.array([(0.052, -0.01), (0.052, 0.022), (0.046, 0.030), (0.0005, 0.032)]), sides=24, mat="polished").at(frame((0.90, -0.86, 0.790), out=(0.35, 0, 1), up=(0, 1, 0))))
    car.add("Body", box((0.98, -1.46, 0.605), (1.085, -1.02, 0.625), 0.004, "tread"), size=0.08)
    car.add("Body", box((-0.90, -1.66, 0.480), (-0.52, -0.80, 0.800), 0.012, "frame"), size=0.08)
    for x, z in ((-1.060, 0.500), (-0.965, 0.790)):
        car.add("Body", box((x, -1.60, z - 0.024), (-0.86, -0.80, z), 0.004, "tread"), size=0.07)
        car.add("Body", box((x, -1.60, z - 0.024), (x + 0.006, -0.80, z + 0.014), 0.002, "tread"), size=0.07)
    for y in (-1.595, -0.815):
        car.add("Body", box((-1.045, y - 0.006, 0.480), (-0.90, y + 0.006, 0.790), 0.002, "frame"))


def link(a, b, spin, r=0.0085, w=0.030):
    """One link of a chain from a to b."""
    n = float(np.linalg.norm(b - a)) * 1.45
    o = np.vstack([[(w / 2 * math.cos(t) * 0.8, n / 2 - w / 2 + w / 2 * math.sin(t), 0) for t in np.linspace(0, math.pi, 5)], [(w / 2 * math.cos(t) * 0.8, -n / 2 + w / 2 + w / 2 * math.sin(t), 0) for t in np.linspace(math.pi, 2 * math.pi, 5)]])
    f = frame((a + b) / 2, out=np.cross(unit(b - a), (math.cos(spin), math.sin(spin), 0.3)), up=b - a)
    return pipe(np.vstack([o, o[:1]]), r / 1.6, 5, mat="steel").at(f)


def tipper(car):
    y0, y1, w = FRONT, BACK, IN
    # Sides: a smooth sheet inside, posts, a boxed top rail, a rail along the floor that sheds the dirt.
    for s in (-1, 1):
        side = lambda a, b, r=0.004, mat="body": box((s * a[0], a[1], a[2]), (s * b[0], b[1], b[2]), r, mat)
        car.add("Body", side((w, y1 + 0.10, FLOOR - 0.03), (w + 0.007, y0, TOP), 0.001))
        car.add("Body", side((w - 0.016, y1 + 0.08, TOP - 0.020), (w + 0.098, y0 + 0.004, TOP + 0.085), 0.012), size=0.045)
        rail = np.array([(w + 0.004, 1.330), (w + 0.140, 1.318), (w + 0.142, 1.422), (w + 0.004, 1.530)])
        car.add("Body", facing_out(sweep(np.array([(s * 0.0, y, 0.0) for y in np.linspace(y1 + 0.10, y0, 30)]), rail * (s, 1), mat="body")), size=0.05)
        for y in np.linspace(y1 + 0.80, y0 - 0.62, 5):
            q = np.array([(w + 0.005, 1.500), (w + 0.108, 1.440), (w + 0.092, TOP - 0.015), (w + 0.005, TOP - 0.015)])
            car.add("Body", facing_out(sweep(np.array([(0, y - 0.052, 0), (0, y + 0.052, 0)]), q * (s, 1), mat="body")), size=0.05)
        # Corner posts, the rear ones taller than the sides.
        car.add("Body", side((w + 0.004, y0 - 0.105, 1.32), (w + 0.112, y0 + 0.004, 2.30), 0.008), size=0.05)
        car.add("Body", side((w - 0.010, y1 - 0.005, 1.215), (w + 0.142, y1 + 0.150, 2.440), 0.010), size=0.045)
        # The cab guard's cheeks.
        cheek = np.array([(y0 + 0.004, 2.20), (y0 + 0.004, 2.665), (-1.02, 2.735), (-1.02, 2.615), (-1.28, 2.580)])
        car.add("Body", plate(cheek if s > 0 else cheek[::-1] * (-1, 1), 0.007, 0.001, step=0.08, mat="body").at(frame((s * (w + 0.006), 0, 0), out=(s, 0, 0), up=(0, 0, 1))), size=0.06)
        # Hinge pins, latch and its rod, chains.
        car.add("Body", turned_x(np.array([(0.026, -0.09), (0.026, 0.05), (0.0005, 0.052)]), (s * (w + 0.09), y1 - 0.040, 2.350), 14, "steel", s) + side((w + 0.02, y1 - 0.075, 2.30), (w + 0.05, y1 + 0.02, 2.40), 0.006) + side((w + 0.09, y1 - 0.075, 2.30), (w + 0.12, y1 + 0.02, 2.40), 0.006))
        car.add("Body", side((w + 0.03, y1 - 0.060, 1.275), (w + 0.075, y1 + 0.02, 1.345), 0.008, "steel") + pipe(np.array([(s * (w + 0.155), y1 + 0.10, 1.300), (s * (w + 0.155), y0 - 0.10, 1.300)]), 0.010, 8, mat="steel"), size=0.2)
        a, b = np.array([s * (w + 0.10), y1 - 0.02, 1.90]), np.array([s * (w - 0.06), y1 - 0.055, 1.42])
        sag = [a + (b - a) * k + np.array([s * 0.02, -0.035, 0]) * math.sin(math.pi * k) for k in np.linspace(0, 1, 11)]
        car.add("Body", Geo.join([link(p, q, 1.57 * k) for k, (p, q) in enumerate(zip(sag[:-1], sag[1:]))]), size=0.2)
    # Front wall, guard over the cab, floor, the load.
    car.add("Body", box((-w, y0 - 0.007, FLOOR - 0.03), (w, y0, 2.672), 0.001, "body"))
    for x in (-0.70, 0.0, 0.70):
        car.add("Body", box((x - 0.045, y0, 1.36), (x + 0.045, y0 + 0.060, 2.655), 0.006, "body"))
    for (ya, za), (yb, zb) in (((y0 - 0.006, 2.668), (-1.50, 2.704)), ((-1.50, 2.704), (-1.02, 2.737))):
        f = frame((0, (ya + yb) / 2, (za + zb) / 2), out=(0, -(zb - za), yb - ya), up=(0, 1, 0))
        car.add("Body", tilted((2 * w + 0.012, math.hypot(yb - ya, zb - za) + 0.002, 0.008), f, 0.0015, "body"))
    car.add("Body", box((-w - 0.008, -1.030, 2.615), (w + 0.008, -1.004, 2.745), 0.006, "body"))
    car.add("Body", box((-w, y1 + 0.06, FLOOR - 0.026), (w, y0, FLOOR), 0.002, "inside"), size=0.12)
    n, m = 34, 60
    X, Y = np.meshgrid(np.linspace(-w + 0.002, w - 0.002, n), np.linspace(y1 + 0.16, y0 - 0.010, m), indexing="ij")
    P = np.stack([X.ravel(), Y.ravel(), np.zeros(n * m)], 1)
    heap = sum(a * np.exp(-((P[:, 0] - x) ** 2 / 0.52 + (P[:, 1] - y) ** 2 / 0.62)) for a, x, y in ((0.52, 0.05, -3.05), (0.46, -0.06, -4.20), (0.22, 0.05, -5.10)))
    P[:, 2] = 1.985 + heap + 0.070 * (noise3(P, 0.30, 4, 3) - 0.5) + 0.050 * (noise3(P, 0.07, 9, 2) - 0.5)
    tone = 0.72 + 0.56 * noise3(P, 0.055, 12, 2)
    k = np.arange(n * m).reshape(n, m)
    q = np.stack([k[:-1, :-1], k[1:, :-1], k[1:, 1:], k[:-1, 1:]], -1).reshape(-1, 4)
    car.add("Body", facing(Geo(P, np.vstack([q[:, [0, 1, 2]], q[:, [0, 2, 3]]]), P[:, :2], mat="gravel", C=np.repeat(tone[:, None], 3, 1)), (0, -3.8, 9)), size=0.2, angle=70)
    # Tailgate: a sheet in a frame, one rib across, three upright.
    g = lambda x0, x1, z0, z1, d=0.058: car.add("Body", box((x0, y1 - d, z0), (x1, y1 + 0.004, z1), 0.006, "body"), size=0.05)
    car.add("Body", box((-w + 0.012, y1 - 0.002, 1.330), (w - 0.012, y1 + 0.006, 2.330), 0.001, "body", 0.07))
    for z0, z1 in ((1.330, 1.420), (1.745, 1.815), (2.235, 2.330)):
        g(-w + 0.012, w - 0.012, z0, z1)
    for x in (-w + 0.060, -0.500, 0.500, w - 0.060):
        g(x - 0.046, x + 0.046, 1.400, 2.260, 0.050)
    for words, z in (("KEEP BACK", 2.066), ("200 FEET", 1.940)):
        car.write(words, 0.086, frame((0.012, y1, z), out=(0, -1, 0)), "legend")
    # The rear sill with its lamps; the plate; the cluster in the middle.
    car.add("Body", box((-w - 0.02, y1 + 0.015, 1.055), (w + 0.02, y1 + 0.060, 1.330), 0.006, "body"), size=0.05)
    r = lambda x, z: frame((x, y1 + 0.013, z), out=(0, -1, 0))
    for s in (-1, 1):
        car.add("Body", round_lamp(r(s * 0.930, 1.190), 0.054) + round_lamp(r(s * 0.785, 1.190), 0.054) + round_lamp(r(s * 0.640, 1.190), 0.054, lens="legend"), size=0.05)
        car.add("Body", lathe(np.array([(0.040, 0.0), (0.038, 0.006), (0.0005, 0.007)]), sides=24, mat="red_mark").at(r(s * 1.045, 1.275)))
        car.add("Body", marker(frame((s * (w + 0.143), y1 + 0.075, 1.40), out=(s, 0, 0), up=(0, 0, 1)), 0.10, 0.045, 0.026, "red_mark") + marker(frame((s * (w + 0.143), y0 - 0.12, 1.370), out=(s, 0, 0), up=(0, 0, 1)), 0.10, 0.045, 0.026), size=0.06)
        car.socket("LampTailL" if s < 0 else "LampTailR", (s * 0.930, y1 - 0.005, 1.190))
    for x in (-0.16, 0.0, 0.16):
        car.add("Body", marker(r(x, 1.292), 0.095, 0.040, 0.026, "red_mark"), size=0.06)
    car.add("Body", box((-0.525, y1 + 0.004, 1.085), (-0.205, y1 + 0.016, 1.248), 0.003, "black"))
    plate_at(car, frame((-0.365, y1 + 0.003, 1.166), out=(0, -1, 0)))
    # Under the floor: cross bearers, the long sills on the frame, hoist, hinge.
    for y in np.arange(y1 + 0.22, y0, 0.305):
        car.add("Body", box((-w - 0.09, y - 0.028, 1.200), (w + 0.09, y + 0.028, FLOOR - 0.024), 0.004, "body"), size=0.12)
    for s in (-1, 1):
        car.add("Body", girder(np.array([(s * 0.440, y1 + 0.08, 1.112), (s * 0.440, -3.8, 1.112), (s * 0.440, y0, 1.112)]), 0.180, 0.065, 0.009, "body", open_to=s), size=0.12)
        car.add("Body", box((s * 0.475, y1 + 0.02, 0.94), (s * 0.535, y1 + 0.20, 1.14), 0.010, "frame") + turned_x(np.array([(0.030, -0.06), (0.030, 0.06), (0.0005, 0.062)]), (s * 0.505, y1 + 0.10, 1.030), 14, "steel", s))
        car.add("Body", sweep(np.array([(s * 0.22, -2.85, 0.84), (s * 0.22, -4.05, 1.10)]), rect(-0.025, -0.05, 0.025, 0.05), mat="body"), size=0.15)
    car.add("Body", pipe(np.array([(0, -2.75, 0.80), (0, -3.70, 0.98)]), 0.085, 18, mat="frame") + pipe(np.array([(0, -3.70, 0.98), (0, -4.05, 1.05)]), 0.050, 14, mat="chrome"), size=0.12)
    # Mud flaps behind the twins, and their hangers; a ladder at the left front corner.
    for s in (-1, 1):
        x0, x1 = (0.60, 1.215) if s > 0 else (-1.215, -0.60)
        car.add("Body", flap(x0, x1, -BASE - 0.700, 0.235, 0.930), size=0.09)
        car.add("Body", box((s * 0.44, -BASE - 0.715, 0.925), (s * 1.215, -BASE - 0.680, 0.965), 0.004, "frame"))
    for x in (-w - 0.150,):
        for y in (y0 - 0.150, y0 - 0.510):
            car.add("Body", box((x - 0.012, y - 0.018, 0.760), (x + 0.012, y + 0.018, 2.225), 0.004, "body"), size=0.08)
        for z in (0.785, 1.085, 1.560, 1.830, 2.080):
            car.add("Body", box((x - 0.012, y0 - 0.510, z - 0.014), (x + 0.012, y0 - 0.150, z + 0.014), 0.004, "body"), size=0.08)
    for x, z, a in ((-0.95, 1.30, 0.8), (0.93, 1.31, 0.9), (0.5, 1.74, 0.6), (-0.51, 1.75, 0.7), (0.0, 1.33, 0.5)):
        car.stain((x, y1 - 0.04, z), 0.035, 0.32, a)
    for s in (-1, 1):
        for y in (-2.9, -3.6, -4.4, -5.2):
            car.stain((s * (w + 0.10), y, 1.46), 0.045, 0.16, 0.6)


SHOTS = {"q": ((4.6, 5.2, 1.9), (0, -1.9, 1.25), 30), "rear": ((-4.2, -10.6, 2.0), (0, -3.6, 1.25), 30), "side": ((11.5, -2.4, 1.5), (0, -2.4, 1.30), 27), "left": ((-6.0, 3.2, 1.7), (0, -2.2, 1.25), 32), "front": ((0.0, 7.6, 1.6), (0, 0, 1.25), 26),
         "back": ((0.0, -12.2, 1.9), (0, -5.6, 1.35), 24), "cab": ((3.0, 1.7, 2.0), (0.3, -0.7, 1.55), 34), "lip": ((2.5, 3.4, 1.95), (0.0, 0.6, 1.45), 32)}

if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    bpy.ops.wm.read_factory_settings(use_empty=True)
    car = Vehicle("truck", 0.925, -5.745, seed=2)
    plate_picture(car, "GRAVL 27")
    front_end(car, "cab")
    chassis(car, BASE, rear=BACK + 0.12)
    wheels(car, BASE, lambda rear: spoke_wheel(rear))
    cab(car), seats(car), at_the_wheel(car), steps(car), tipper(car)
    car.finish(samples=0 if "quick" in args else 5)
    views(car, {k: SHOTS[k] for k in args if k in SHOTS}, samples=16)
