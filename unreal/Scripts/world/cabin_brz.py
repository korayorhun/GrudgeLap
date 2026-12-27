"""The brz's cabin (Subaru BRZ, 2012-20), from photographs: straight dash with the leaf-shaped middle vent and the silver trim panel, three round instruments under a wide hood, small three-spoke wheel, black with
red stitching.

blender --background --factory-startup --python cabin_brz.py [-- quick] [to=<folder>]     (quick: no occlusion)"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cabin_lib import *  # noqa: E402,F403
from cabin_old import thin  # noqa: E402

QUICK = "quick" in sys.argv
TO = next((a[3:] for a in sys.argv if a.startswith("to=")), None)
car = start("brz")
car.drop(node="mesh_")                                          # the Mercedes's cabin that stood in this car
X = -0.345                                                      # the driver's middle
car.seat(eye=(X, -0.236, 0.438))

car.material("C_Skin", "plastic_coarse", 0.033, rough=1.02)
car.material("C_Smooth", "softskin", 0.034, rough=1.05)
car.material("C_Hard", "plastic_fine", 0.032, rough=1.08, bump=0.6)
car.material("C_Small", "plastic_fine", 0.031, rough=0.95, bump=0.35)
car.material("C_Tunnel", "plastic_fine", 0.030, rough=1.25, bump=0.5)
car.material("C_Gloss", "gloss_black", 0.030)
car.material("C_Silver", "metal_satin", (0.50, 0.50, 0.51), rough=1.15)
car.material("C_Trim", "metal_satin", (0.265, 0.270, 0.280), rough=1.05, metal=0)      # silver paint on plastic: it stays light in the shade, bare metal does not
car.material("C_Wheel", "leather_wheel", 0.031)
car.material("C_Perf", "lining_vinyl", 0.031, rough=0.66, bump=0.8, specular=0.50, lean=0.55, sheen=1.30)      # as the leather beside it on the rim (cabin_lib.py, DULL)
car.material("C_Pad", "leather_fine", 0.032, rough=1.05)
car.material("C_Thread", "thread", (0.42, 0.018, 0.014))
car.material("C_Pillar", "plastic_fine", (0.150, 0.150, 0.152), rough=1.1, bump=1.2, size=1.9)       # the coarse tile is a scan of hide: seen square on, half a metre away, a pillar in it is wrinkled skin
car.material("C_Lining", "lining_cloth", (0.300, 0.300, 0.298))
car.material("C_Visor", "lining_cloth", (0.262, 0.262, 0.262), size=0.62)
car.material("C_Leather", "leather_seat", 0.032)
car.material("C_Cloth", "cloth_a", 0.040)
car.material("C_Carpet", "carpet", 0.035)

W = frame((X, 0.222, 0.160), (0, -0.934, 0.358))               # the wheel's hub, z up the column
F = frame((X, 0.424, 0.2090), (0, -0.945, 0.326))              # the instruments' faces, the middle the rev counter's
UP, AHEAD = np.array([0, 0, 1.0]), np.array([0, 1.0, 0])

# --- the dashboard's skin ------------------------------------------------------------------------------------------------------------------------------------------------------
GX = np.array([0, 0.10, 0.20, 0.30, 0.426, 0.568, 0.678, 0.722])
GY = np.array([0.796, 0.791, 0.780, 0.762, 0.732, 0.682, 0.632, 0.590])
GZ = np.array([0.248, 0.2475, 0.246, 0.244, 0.242, 0.236, 0.233, 0.236])
smooth = lambda t: np.clip(t, 0, 1) ** 2 * (3 - 2 * np.clip(t, 0, 1))


def section(x):
    """The skin's corners at x, from the foot over the face and the crest to the windscreen."""
    a = abs(x)
    end = float(smooth((a - 0.52) / 0.18))
    back = 0.030 * (a / 0.70) ** 3                               # the ends lean away
    low = 0.012 * (a / 0.70) ** 2.5
    return [(x, 0.505 + back, -0.190), (x, 0.438 + back, -0.165), (x, 0.390 + back, -0.006), (x, 0.375 + back, 0.022), (x, 0.390 + back, 0.050),
            (x, 0.408 + back - 0.012 * end, 0.190 - 0.010 * end), (x, 0.434 + back, 0.2475 - low), (x, float(np.interp(a, GX, GY)) - 0.008, float(np.interp(a, GX, GZ)) - 0.011)]


XS = [-0.692, -0.640, -0.560, -0.44, -0.30, -0.16, 0.0, 0.16, 0.30, 0.44, 0.560, 0.640, 0.692]
bare = loft([section(x) for x in XS], [0, 0.012, 0.012, 0.012, 0.010, 0.030, 0.048, 0], 0.010, ABOVE)


def thrown(points, y=0.10, s=None):
    """Places of a front view (x, z) thrown onto the dash along the car: (u, v)."""
    return (s or bare).drop([(p[0], y, p[1]) for p in points], (0, 1, 0))


def round_crest(points, s, crest, far=1.1):
    """A front view's outline as a hole in the dash: below `crest` thrown from the front, what is higher laid on the top behind it."""
    low = [i for i, p in enumerate(points) if p[1] < crest]
    out = np.zeros((len(points), 2))
    out[low] = thrown([points[i] for i in low], s=s)
    high = [i for i, p in enumerate(points) if p[1] >= crest]
    if high:
        out[high] = laid([(points[i][0], (0.436 if far > 1 else 0.423) + far * (points[i][1] - crest)) for i in high], s)
    return out


def laid(points, s=None):
    """Places of the plan (x, y) thrown onto the dash from above: (u, v)."""
    return (s or bare).drop([(p[0], p[1], 0.60) for p in points], (0, 0, -1))


U0, V_CREST = float(bare.find((0, 0.434, 0.247))[0]), float(bare.find((0, 0.434, 0.247))[1])


def brow(uv):
    """The skin swells round the middle vent."""
    d = uv[:, 1] - V_CREST
    return 0.017 * np.exp(-np.abs((uv[:, 0] - U0) / 0.150) ** 2.6) * np.where(d > 0, np.exp(-(d / 0.115) ** 2), np.exp(-(d / 0.035) ** 2))


skin = bare.lifted(Lift(brow), wave(0.0005, 0.16, 11))

# --- the middle vent: a leaf-shaped pod -------------------------------------------------------------------------------------------------------------------------------------
P = frame((0.0, 0.392, 0.2205), (0, -0.996, -0.085))


def leaf(w, up, down, tip=0.010, n=44):
    """A leaf's outline, w wide, its upper arch `up` and its lower one `down` high; counter-clockwise from the right tip."""
    a = np.linspace(-1, 1, n)
    top = np.stack([a[::-1] * w / 2, up * (1 - np.abs(a[::-1]) ** 2.1)], 1)
    low = np.stack([a * w / 2, -down * (1 - np.abs(a) ** 2.6)], 1)
    return evenly(rounded(np.vstack([top[:-1], low[:-1]]), [tip] + [0.004] * (n - 2) + [tip] + [0.004] * (n - 2), True, 5), 0.004, True)


def grid_vent(outline, levels, uprights, tilt=-10.0, back=0.006, chord=0.012, thick=0.0018, mat="C_Small"):
    """Vanes that fill an opening of any shape: level ones in front, upright ones behind; face coordinates, the opening's skin at z = 0."""
    o = np.asarray(outline, float)
    d = np.roll(o, -1, 0) - o
    def span(axis, value):
        k = (value - o[:, axis]) / np.where(np.abs(d[:, axis]) < 1e-9, 1e-9, d[:, axis])
        q = (o + d * k[:, None])[(k >= 0) & (k < 1)][:, 1 - axis]
        return (q.min(), q.max()) if len(q) > 1 else None
    out = []
    for y in levels:
        s = span(1, y)
        if s:
            out.append(block(s[1] - s[0] - 0.0008, thick, chord, thick * 0.45, 0.0006, mat=mat).move(0, 0, -chord / 2).turn(tilt, (1, 0, 0)).move((s[0] + s[1]) / 2, y, -back - chord / 2))
    for x in uprights:
        s = span(0, x)
        if s:
            out.append(block(0.0015, s[1] - s[0], 0.012, 0.0006, 0.0005, mat=mat).move(x, (s[0] + s[1]) / 2, -back - chord - 0.014))
    return Geo.join(out)


def middle_vent():
    o = leaf(0.336, 0.0405, 0.0340)
    n = outward(o)
    q = P[:3, 3] + o[:, :1] * P[:3, 0] + o[:, 1:] * P[:3, 1]
    out = n[:, :1] * P[:3, 0] + n[:, 1:] * P[:3, 1]
    f = P[:3, 2]
    ring = loft(np.stack([q - f * 0.030, q + f * 0.002, q + out * 0.0085 + f * 0.0005, q + out * 0.0105 - f * 0.010, q + out * 0.0085 - f * 0.040], 1), [0, 0.0016, 0.0038, 0.004, 0], 0.006, ABOVE, closed=True)
    car.add("Cabin_Dash", ring.sheet(0.006, "C_Hard"), 0.010)
    floor = -0.012
    whole = offset(o, -0.0006)
    halves = []
    for s in (-1, 1):
        h = clip2(offset(o, -0.0050), (s * 0.0190, 0), (s, 0))
        halves.append(rounded(evenly(h, 0.004, True), 0.0025, True, 3))
    holes = [Hole(h, 0.034, 0.0010, floor="C_Dark", wall="C_Tunnel") for h in halves]
    slots = [Hole(rect(s * 0.0072 - 0.0038, -0.0200, s * 0.0072 + 0.0038, 0.0230, 0.0012), 0.010, 0.0005, floor="C_Dark") for s in (-1, 1)]
    face = panel(Plane(shifted(np.eye(4), z=floor)), whole, holes + slots, 0.0008, 0.003, 0.010, mat="C_Small")
    vanes = Geo.join([grid_vent(h, (-0.0225, -0.0085, 0.0055, 0.0195), [s * x for x in (0.036, 0.056, 0.076, 0.096, 0.116, 0.134)], tilt=t).move(0, 0, floor) for h, s, t in zip(halves, (-1, 1), (-12, -9))])
    ribs = lambda a, r, z: r - 0.0005 * (np.cos(a * 60) > 0.2)
    wheel_ = lathe(bent([(0.0265, -0.0034), (0.0272, -0.0026), (0.0272, 0.0026), (0.0265, 0.0034)], 0.0005, 2), 240, mat="C_Small", wobble=ribs).turn(90, (0, 1, 0))
    discs = Geo.join([wheel_.move(s * 0.0072, 0.0015, floor - 0.0215) for s in (-1, 1)])
    tabs = Geo.join([block(0.024, 0.0060, 0.0075, 0.0018, 0.0012, crown=0.0006, mat="C_Chrome").move(s * 0.082, y, floor - 0.007) for s, y in ((-1, 0.0055), (1, 0.0050))])
    car.add("Cabin_Dash", (face + vanes + discs + tabs).at(P), 0.010)
    return o


# --- the trim panel, the radio ----------------------------------------------------------------------------------------------------------------------------------------------
def trim_outline(grow=0.0):
    arch = [(0.532, 0.0590), (0.500, 0.1370), (0.455, 0.1560), (0.390, 0.1705), (0.310, 0.1800), (0.225, 0.1848), (0.14, 0.1862), (-0.122, 0.1862), (-0.128, 0.0555), (0.10, 0.0560), (0.33, 0.0572)]
    return offset(evenly(rounded(arch, [0.007, 0.016, 0.10, 0.2, 0.3, 0.3, 0.2, 0.004, 0.006, 0, 0], True, 6), 0.004, True), grow)


def radio_face():
    """The head unit: glossy front, screen, two rows of keys, two knobs."""
    w, h = 0.1780, 0.0985
    r = Picture(car, "radio", 0.1290, 0.0745, 2048, "#0a0d14", 0.22, 0.003)
    grey, blue, white = "#8fa3b8", "#2f6fb4", "#dfe8f0"
    r.shape(box2(0.1290, 0.0110, 0).__add__((0, 0.03175)), "#16202e")
    r.words("FM1", -0.0555, 0.0318, 0.0042, white, "seguisb").words("RADIO", 0.0, 0.0318, 0.0040, grey, "seguisb", spacing=0.0006)
    r.words("98.5", -0.0060, 0.0105, 0.0135, white, "seguisb").words("MHz", 0.0265, 0.0070, 0.0050, grey, "seguisb").words("ST", -0.0420, 0.0065, 0.0040, blue, "seguisb")
    for i in range(6):
        x = -0.0525 + i * 0.0210
        r.shape(box2(0.0190, 0.0150, 0.0016) + (x, -0.0135), "#1c2a3c" if i != 2 else "#2a5f96")
        r.words(str(i + 1), x - 0.0062, -0.0095, 0.0024, grey, "seguisb").words(("88.4", "92.0", "98.5", "101.6", "104.0", "107.4")[i], x + 0.0005, -0.0155, 0.0037, white, "seguisb")
    for i, s in enumerate(("TUNE", "SEEK", "SCAN", "BAND", "SOUND")):
        x = -0.0512 + i * 0.0256
        r.shape(box2(0.0236, 0.0095, 0.0014) + (x, -0.0305), "#131c29")
        r.words(s, x, -0.0305, 0.0029, grey, "seguisb")
    r.done(lit=(0.9, 0.9, 0.9))
    body = panel(FLAT.lifted(Lift(lambda uv: -0.0012 * (2 * uv[:, 0] / w) ** 2)), box2(w, h, 0.0050, 6), [Hole(box2(0.1294, 0.0749, 0.0015) + (0, 0.0035), 0.0010, 0.0004)], 0.0014, 0.012, 0.010, mat="C_Gloss")
    made = body + r.face(box2(0.1292, 0.0747, 0.0010) + (0, 0), z=0).move(0, 0.0035, -0.0009)
    for s, names in ((-1, ("MAP", "DEST", "INFO", "SET")), (1, ("AUDIO", "MEDIA", "PHONE", "ILLUM"))):
        for i, t in enumerate(names):
            made += button(0.0160, 0.0105, 0.0010, 0.0016, 0.0005, 0.0003, 0.0004, 0.004, "C_Small", text(t, 0.0021, "seguisb")).geo.move(s * 0.0768, 0.0375 - i * 0.0135, -0.0010)
        made += (knob(0.0082, 0.0100, 40, 0.0003, 0.0010, 0.95, None, 0.0, "C_Small", cap="C_Gloss").geo + lathe(bent([(0.0112, -0.0005), (0.0110, 0.0010), (0.0086, 0.0010)], 0.0004, 2), 60, mat="C_Silver")).move(s * 0.0768, -0.0335, -0.0010)
    made += text("CD", 0.0022, "seguisb").move(-0.055, -0.0442, 0.0001) + text("6.1 AUDIO SYSTEM", 0.0017, "segoeui").move(0.045, -0.0442, 0.0001)
    return made, box2(w + 0.0014, h + 0.0014, 0.0056, 6)


def face_parts():
    """The skin itself with its holes, the silver panel, the radio."""
    lay = offset(trim_outline(), 0.0045)
    lay_uv = thrown(lay)
    vent_hole = round_crest(offset(leaf(0.336, 0.0405, 0.0340), 0.0030) + (P[0, 3], P[2, 3]), skin, 0.238, 0.25)
    hood_hole = round_crest(offset(hood_opening(), 0.003) + (X, 0.2090), bare, 0.238)
    ends = []
    things = []
    for s in (-1, 1):
        at = thrown([(s * 0.620, 0.112)])[0]
        f = round_vent(0.0480, 4, 0.045, -12, 8 * s, 0.0075, 0.0060, "C_Small", ring="C_Silver")
        ends.append((f, *at))
    holes, geo = fit(skin, ends)
    # A defroster slot along the windscreen, loudspeaker nets at the ends of the top.
    slot = laid(np.vstack([[(x, np.interp(abs(x), GX, GY) - 0.034) for x in np.linspace(-0.50, 0.50, 60)], [(x, np.interp(abs(x), GX, GY) - 0.054) for x in np.linspace(0.50, -0.50, 60)]]), s=bare)
    holes.append(Hole(rounded(slot, 0.004, True, 3), 0.014, 0.0012, floor="C_Dark"))
    fins = []
    for x in np.arange(-0.486, 0.4861, 0.018):
        q = laid([(x, np.interp(abs(x), GX, GY) - 0.044)])[0]
        fins.append(taper(box2(0.0024, 0.0205), box2(0.0018, 0.0205), 0.0125, 0.0005, 2, mat="C_Small").at(skin.frame(*q, out=-0.0135)))
    nets = []
    for s in (-1, 1):
        c = laid([(s * 0.575, 0.575)])[0]
        net = np.stack([0.062 * np.cos(np.linspace(0, 2 * np.pi, 60, False)), 0.034 * np.sin(np.linspace(0, 2 * np.pi, 60, False))], 1)
        net = moved2(net, 0, 0, s * 24) + c
        holes.append(Hole(net, 0.0014, 0.0008, floor="C_Net"))
        nets.append(net)
    split = [float(bare.find((x, 0.375, 0.0205))[1]) for x in (-0.6, 0, 0.6)]
    v = float(np.mean(split))
    top = rect(0.0015, v + 0.0005, bare.U - 0.0015, bare.V - 0.001, 0.004)
    holes += [Hole(vent_hole, 0.004, 0.001), Hole(hood_hole, 0.004, 0.001)]
    lines = groove(lay_uv, 0.0042, 0.0042, True)
    car.add("Cabin_Dash", panel(skin.lifted(lines), top, holes, 0.0025, 0.010, 0.0085, mat="C_Skin") + geo + Geo.join(fins), 0.012)
    car.add("Cabin_Dash", panel(bare.lifted(wave(0.0004, 0.2, 5)), rect(0.0015, 0.002, bare.U - 0.0015, v - 0.0005, 0.004), (), 0.0025, 0.010, 0.012, mat="C_Hard"), 0.015)
    # The silver panel: a hard shell 2.5 mm proud, a parting line beside the radio.
    made, hole = radio_face()
    f = frame(*[np.asarray(bare.at([thrown([(0.0, 0.1145)])[0]])[0]), (0, -1, 0.0)][:1], bare.normal([thrown([(0.0, 0.1145)])[0]])[0])
    shell_ = Surface(bare.at(np.stack(np.meshgrid(np.linspace(*sorted((thrown([(-0.16, 0.1)])[0][0], thrown([(0.56, 0.1)])[0][0])), 60), np.linspace(thrown([(0.1, 0.0505)])[0][1], thrown([(0.1, 0.1880)])[0][1], 24), indexing="ij"), -1).reshape(-1, 2), 0.0028).reshape(60, 24, 3))
    shell_ = shell_.lifted(wave(0.00025, 0.22, 4))
    o = shell_.drop([(p[0], 0.10, p[1]) for p in trim_outline()], (0, 1, 0))
    cut = shell_.drop([(0.150, 0.10, 0.11)], (0, 1, 0))[0][0]
    h = shell_.drop([tuple(f[:3, 3] + f[:3, 0] * a + f[:3, 1] * b) for a, b in hole], f[:3, 2])
    left, right = clip2(o, (cut - 0.0003, 0), (-1, 0)), clip2(o, (cut + 0.0003, 0), (1, 0))
    car.add("Cabin_Dash", panel(shell_, left, [Hole(h, 0.008, 0.0010)], 0.0011, 0.006, 0.010, mat="C_Trim") + panel(shell_, right, (), 0.0011, 0.006, 0.010, mat="C_Trim") + made.at(shifted(f, z=0.0030)), 0.012)
    car.live("clock", shifted(f, 0.0545, 0.0318 + 0.0035, 0.0030 - 0.0009 + 0.0003), 0.0180, 0.0060)
    # The bright line under it.
    line = [(x, 0.0500 + 0.004 * (x / 0.53) ** 2) for x in np.linspace(0.155, 0.527, 40)]
    q = bare.at(thrown(line), 0.0008)
    car.add("Cabin_Dash", sweep(q, box2(0.0035, 0.0028, 0.0010, 3), up=bare.normal(thrown(line)), mat="C_Silver"), 0.02)


# --- the hood over the instruments --------------------------------------------------------------------------------------------------------------------------------------------
def hood_opening():
    """The hood's inner edge, counter-clockwise from the bottom's middle: (across, up) in the lip's plane."""
    p = [(0.0, -0.058), (0.120, -0.060), (0.150, -0.046), (0.158, 0.000), (0.140, 0.044), (0.080, 0.074), (0.0, 0.0820), (-0.090, 0.0765), (-0.155, 0.046), (-0.178, 0.000), (-0.170, -0.046), (-0.140, -0.060)]
    return evenly(spline(np.array(p), 0.004, True), 0.006, True)


L = frame((X, 0.356, 0.2090), (0, -0.972, -0.235))              # the lip's plane: its top leans to the driver


def hood():
    o = hood_opening()
    n = outward(o)
    p = L[:3, 3] + o[:, :1] * L[:3, 0] + o[:, 1:] * L[:3, 1]
    out = n[:, :1] * L[:3, 0] + n[:, 1:] * L[:3, 1]
    up, low = np.clip(n[:, 1], 0, 1), np.clip(-n[:, 1], 0, 1)
    top, low = smooth(up * 1.15)[:, None], smooth(low * 1.15)[:, None]
    flank = np.clip(1 - top - low, 0, 1)
    inner = L[:3, 3] + (o * (0.90, 0.955))[:, :1] * L[:3, 0] + (o * (0.90, 0.955))[:, 1:] * L[:3, 1]
    B = shifted(F, z=0.0120)
    t = ((B[:3, 3] - B[:3, 2] * 0.004 - inner) @ B[:3, 2]) / (AHEAD @ B[:3, 2])
    deep = inner + AHEAD * t[:, None]
    lip = p + out * (0.0125 * top + 0.0110 * flank + 0.010 * low) + AHEAD * 0.0015
    mid = p + out * (0.010 * top + 0.016 * flank + 0.010 * low) + AHEAD * (0.120 * top + 0.035 * flank + 0.030 * low)
    far = p + out * (0.004 * top + 0.012 * flank + 0.008 * low) + AHEAD * (0.300 * top + 0.075 * flank + 0.06 * low) - UP * (0.062 * top)
    s = loft(np.stack([deep, p, lip, mid, far], 1), [0, 0.0030, 0.0070, 0.050, 0], 0.008, ABOVE, closed=True)
    s = s.lifted(wave(0.0003, 0.15, 3, s.U))
    v = s.rows(1, 0.009)
    edge = s.find(p[len(p) // 2])[1]
    way = math.copysign(1, s.find(lip[len(p) // 2])[1] - edge)
    cut = v[np.argmin(np.abs(v - (edge - way * 0.006)))]
    a, b = (v[v <= cut], v[v >= cut]) if way > 0 else (v[v >= cut], v[v <= cut])
    u = s.rows(0, 0.008)
    car.add("Cabin_Dash", s.sheet(mat="C_Tunnel", u=u, v=a) + s.sheet(mat="C_Smooth", u=u, v=b), 0.010)
    return deep


# --- the instruments -------------------------------------------------------------------------------------------------------------------------------------------------------
TACH, SIDE = 0.0525, 0.0457                                     # the rings' radii
LEFT, RIGHT = np.array([-0.0779, -0.0147]), np.array([0.0787, -0.0147])
SPEED, REVS = swing(0, 260, 141.0, 382.5), swing(0, 9, 220.5, 431.5)
FUEL, WATER = swing(0, 1, 93, -11), swing(40, 130, 191, 87)
FUEL_AT, WATER_AT = np.array([0.0891, -0.0034]), np.array([0.0891, -0.0277])


def crossing(a, ra, b, rb):
    """Where two circles cut each other: the angles on the first one (radians), lower and upper about the line between them."""
    d = np.asarray(b, float) - a
    far = np.hypot(*d)
    k = math.acos(np.clip((ra * ra + far * far - rb * rb) / (2 * ra * far), -1, 1))
    m = math.atan2(d[1], d[0])
    return m - k, m + k


def arc_(c, r, a0, a1, step=0.0025):
    while a1 < a0:
        a1 += 2 * math.pi
    a = np.linspace(a0, a1, max(3, int((a1 - a0) * r / step)))
    return np.asarray(c, float) + r * np.stack([np.cos(a), np.sin(a)], 1)


def cloud(r0, r1):
    """The three rings' common outline (middle radius r0, side ones r1), counter-clockwise."""
    o = np.zeros(2)
    rl, rh = crossing(o, r0, RIGHT, r1)
    ll, lh = crossing(o, r0, LEFT, r1)
    a, b = crossing(RIGHT, r1, o, r0)
    c, d = crossing(LEFT, r1, o, r0)
    parts = [arc_(RIGHT, r1, b, a), arc_(o, r0, rh, ll), arc_(LEFT, r1, d, c), arc_(o, r0, lh, rl)]
    return np.vstack([q[:-1] for q in parts])


def moon(c, r, r0):
    """A side face without what the middle ring covers."""
    a, b = crossing(c, r, np.zeros(2), r0)
    m0, m1 = crossing(np.zeros(2), r0, c, r)
    back = arc_((0, 0), r0, m0, m1)[::-1]
    o = np.vstack([arc_(c, r, b, a)[:-1], back[:-1]])
    return o if area2(o) > 0 else o[::-1]


WHITE, RED, DIM = "#e9e6df", "#e8261c", "#6e1a16"


def instruments(deep):
    whole = into(shifted(F, z=0.0120), deep)[:, :2]
    whole = offset(whole if area2(whole) > 0 else whole[::-1], -0.0004)
    # The surround: matt plastic with one opening of three circles, a glossy rim along it.
    hole = cloud(TACH + 0.0045, SIDE + 0.0035)
    car.add("Cabin_Dash", panel(Plane(shifted(F, z=0.0120), [wave(0.0002, 0.1, 9)]), whole, [Hole(hole, 0.0135, 0.0018, wall="C_Tunnel", arc=4)], 0.0006, 0.004, 0.010, mat="C_Tunnel"), 0.010)
    d = Picture(car, "dials", 0.262, 0.120, 4096, "#0b0b0d", 0.24, 0.004)
    font = "verdanaz"
    # The middle one: revolutions, the display's window.
    d.disc(0, 0, TACH - 0.0045, "#0d0d0f")
    d.arc(0, 0, 0.0452, REVS(0), REVS(9), 0.00035, DIM)
    d.ticks(0, 0, 0.0404, 0.0443, REVS(np.arange(0, 7.45, 0.1)), 0.00042, WHITE)
    d.ticks(0, 0, 0.0400, 0.0443, REVS(np.arange(0.5, 7.4, 0.5)), 0.00060, WHITE)
    d.ticks(0, 0, 0.0396, 0.0443, REVS(np.arange(0, 7.1, 1)), 0.00105, WHITE)
    for a, b in ((7.44, 7.96), (8.04, 8.46), (8.54, 8.96)):
        d.arc(0, 0, 0.0424, REVS(a), REVS(b), 0.0040, RED)
    d.ticks(0, 0, 0.0396, 0.0443, REVS(np.array([7.4, 8, 8.5, 9])), 0.00045, "#ff5a40")
    d.figures(0, 0, 0.0328, range(0, 10), REVS, 0.0056, WHITE, font, squeeze=0.86)
    d.words("x1000r/min", 0, 0.0268, 0.0021, WHITE, "verdanaz", squeeze=0.80)
    lcd = [(-0.0131, -0.0242), (0.0304, -0.0242), (0.0304, -0.0322), (0.0236, -0.0400), (-0.0131, -0.0400)]
    d.shape(rounded(lcd[::-1], 0.0008, True, 3), "#1a0d0d", 0.16)
    # Left: speed.
    x, y = LEFT
    d.arc(x, y, 0.0389, SPEED(0) - 1, SPEED(260) + 1, 0.00035, DIM)
    d.ticks(x, y, 0.0350, 0.0381, SPEED(np.arange(0, 261, 2)), 0.00034, WHITE)
    d.ticks(x, y, 0.0344, 0.0381, SPEED(np.arange(0, 261, 10)), 0.00055, WHITE)
    d.ticks(x, y, 0.0336, 0.0381, SPEED(np.arange(0, 261, 20)), 0.00090, WHITE)
    d.figures(x, y, 0.0279, range(0, 261, 20), SPEED, 0.0036, WHITE, font, squeeze=0.76)
    d.words("km/h", x + 0.0010, y + 0.0235, 0.0021, WHITE, font, squeeze=0.85)
    # Right: fuel over water.
    for c, scale, marks, words, sign, at in ((FUEL_AT, FUEL, (0, 0.25, 0.5, 0.75, 1), ("E", "F"), "fuel", (0.0128, 0.0160)), (WATER_AT, WATER, (40, 62.5, 85, 107.5, 130), ("C", "H"), "temp", (0.0126, -0.0162))):
        a, b = sorted((float(scale(marks[0])), float(scale(marks[-1]))))
        d.arc(*c, 0.0180, a, b, 0.0003, WHITE)
        d.ticks(*c, 0.0152, 0.0180, scale(np.array([marks[0], marks[-1]])), 0.0007, WHITE).ticks(*c, 0.0163, 0.0180, scale(np.array(marks[1:-1])), 0.0004, WHITE)
        hot = (0.0, 0.07) if sign == "fuel" else (122, 130)
        d.arc(*c, 0.0166, *sorted((float(scale(hot[0])), float(scale(hot[1])))), 0.0022, RED)
        for v, s in zip((marks[0], marks[-1]), words):
            k = math.radians(float(scale(v)))
            d.words(s, c[0] + 0.0218 * math.sin(k), c[1] + 0.0218 * math.cos(k), 0.0036, WHITE, "arialbi", squeeze=0.75)
        d.icon(sign, c[0] + at[0], c[1] + at[1], 0.0040, WHITE)
    # Tell-tales that are always a little visible on a black face.
    for name, x_, y_ in (("battery", 0.0085, 0.0145), ("oil", -0.0085, 0.0145), ("brake", 0.0180, 0.0060)):
        d.icon(name, x_, y_, 0.0040, "#241410")
    d.done(lit=(0.9, 0.9, 0.9))
    r = TACH - 0.0035
    car.add("Cabin_Dash", (d.face(circle(r, 120)) + d.face(moon(LEFT, SIDE - 0.0025, TACH - 0.004)) + d.face(moon(RIGHT, SIDE - 0.0025, TACH - 0.004))).at(F))
    # The rings: turned black bezels, the middle one before the others, a thin bright line on it.
    def ring(c, r, h, a0=0.0, a1=360.0):
        prof = bent([(r + 0.0026, -0.0005), (r + 0.0024, h - 0.0012), (r + 0.0006, h), (r - 0.0014, h - 0.0010), (r - 0.0040, 0.0004), (r - 0.0052, 0.0002)], 0.0008, 3)
        return lathe(prof, 160, a0, a1, mat="C_Small").move(c[0], c[1], 0)
    bezels = ring((0, 0), TACH, 0.0085)
    notch = Geo.join([block(0.0036, 0.0030, 0.0089, 0.0006, 0.0005, mat="C_Tunnel").move(0, TACH + 0.0010, 0).turn(a) for a in (0, 30, 62, 100, 150, 210, 260, 298, 330)])
    for c in (LEFT, RIGHT):
        a, b = crossing(c, SIDE, np.zeros(2), TACH + 0.0010)
        bezels += ring(c, SIDE, 0.0060, math.degrees(b), math.degrees(a) + (360 if a < b else 0))
    fine = lathe(bent([(TACH + 0.0016, 0.0078), (TACH + 0.0012, 0.0088), (TACH + 0.0006, 0.0088)], 0.0003, 2), 160, mat="C_Steel")
    car.add("Cabin_Dash", (bezels + notch + fine).at(F), 0.012)
    # Needles: broad red bars from under wide caps.
    big = needle(0.0408, 0.0, 0.0030, 0.0017, 0.0010, 0.0077, 0.0055, 0.0030)
    left = needle(0.0350, 0.0, 0.0028, 0.0016, 0.0010, 0.0070, 0.0050, 0.0026)
    small = needle(0.0165, 0.0, 0.0024, 0.0016, 0.0009, 0.0074, 0.0046, 0.0022)
    car.needle("rpm", F, big, table(REVS, 0, 9))
    car.needle("speed_kmh", shifted(F, *LEFT), left, table(SPEED, 0, 260))
    car.needle("fuel", shifted(F, *FUEL_AT), small, table(FUEL, 0, 1))
    car.needle("water", shifted(F, *WATER_AT), small, table(WATER, 40, 130))
    car.live("speed", shifted(F, -0.0000, -0.0318, 0.0004), 0.0235, 0.01175, "red")
    car.live("gear", shifted(F, 0.0192, -0.0310, 0.0004), 0.0105, 0.0105, "red")


# --- the steering wheel: 365 mm, black leather, perforated at the sides, red thread, silver lower spoke ----------------------------------------------------------------------------
def wheel():
    leather, field = rim(0.1825, 0.0150, 0.0165, [Stub(-3, 0.0895, 0.058, 0.0190, 0.026, -0.0165), Stub(183, 0.0895, 0.058, 0.0190, 0.026, -0.0165)], bulges=[(40, 0.0022, 13), (140, 0.0022, 13)], seam=22.0, thread=0.00075,
                         pitch=0.0054, seed=8, voxel=0.0023)
    # The sides are perforated leather.
    mid = leather.P[leather.T].mean(1)
    a, r = np.degrees(np.arctan2(mid[:, 1], mid[:, 0])), np.hypot(mid[:, 0], mid[:, 1])
    side = ((a > -38) & (a < 47)) | (a > 133) | (a < -142)
    M, names = leather.M.copy(), list(leather.names)
    names.append("C_Perf")
    M[side & (M == names.index("C_Wheel"))] = len(names) - 1
    leather = leather.like(M=M, names=names)
    seams = []
    for ang in (47, 133, 218, 322):
        c, s = math.cos(math.radians(ang)), math.sin(math.radians(ang))
        t = np.radians(np.arange(0, 360, 8))
        q = np.stack([(0.1675 + 0.0150 * np.cos(t)) * c, (0.1675 + 0.0150 * np.cos(t)) * s, 0.0165 * np.sin(t)], 1)
        q, nrm = field.land(q)
        seams.append(pipe(q - nrm * 0.00025, 0.00060, 6, up=nrm, closed=True, mat="C_Dark"))
    # The airbag's cover: a round pad between the spokes, a sewn ring on it, the emblem in the middle.
    o = np.array([(0.0885, -0.0300), (0.0905, 0.0), (0.0880, 0.0260), (0.0700, 0.0470), (0.0400, 0.0700), (0.0, 0.0780), (-0.0400, 0.0700), (-0.0700, 0.0470), (-0.0880, 0.0260), (-0.0905, 0.0), (-0.0885, -0.0300), (-0.0700, -0.0520),
                  (-0.0400, -0.0730), (0.0, -0.0800), (0.0400, -0.0730), (0.0700, -0.0520)])
    o = evenly(rounded(o, [0.012, 0.05, 0.02, 0.04, 0.05, 0.08, 0.05, 0.04, 0.02, 0.05, 0.012, 0.04, 0.05, 0.08, 0.05, 0.04], True, 5), 0.0035, True)
    ring = circle(0.0600, 160)
    dome = Lift(lambda uv: 0.0105 * (1 - np.clip(np.hypot(uv[:, 0], uv[:, 1]) / 0.105, 0, 1) ** 2) - 0.0022 * smooth((np.hypot(uv[:, 0], uv[:, 1]) - 0.0585) / 0.004))
    base = -0.0085
    cover = panel(Plane(shifted(np.eye(4), z=base), [dome, groove(ring, 0.0010, 0.0014, True), wave(0.0002, 0.07, 6)]), o, [Hole(circle(0.0197, 80), 0.0016, 0.0006, floor="C_Small")], 0.0070, 0.034, 0.0065, arc=6, mat="C_Pad")
    thread = stitches(Plane(shifted(np.eye(4), z=base), [dome]), circle(0.0630, 200), 0.0050, 0.0036, 0.00060, closed=True, seed=3, mat="C_Dark")
    badge = lathe([(0.0192, 0.0), (0.0186, 0.0012), (0.0, 0.0018)], 80, mat="C_Gloss").move(0, 0, base + 0.0088)
    e = np.radians(np.linspace(0, 360, 72, endpoint=False))
    oval = np.stack([0.0165 * np.cos(e), 0.0092 * np.sin(e)], 1)
    logo = ribbon(oval, 0.0010, True, "C_Chrome")
    star_ = lambda x, y, r: sheet2(np.stack([(x + r * (1 if k % 2 == 0 else 0.42) * math.cos(math.radians(90 + 45 * k)), y + r * (1 if k % 2 == 0 else 0.42) * math.sin(math.radians(90 + 45 * k))) for k in range(8)]), mat="C_Chrome", z=0.00006)
    logo += star_(-0.0085, 0.0022, 0.0034) + Geo.join([star_(x, y, 0.0019) for x, y in ((0.0000, 0.0050), (0.0065, 0.0036), (-0.0015, -0.0022), (0.0050, -0.0044), (0.0100, -0.0012))])
    logo = logo.map(lambda q: q + np.stack([0 * q[:, 0], 0 * q[:, 0], base + 0.0107 - 0.0006 * np.hypot(q[:, 0], q[:, 1]) / 0.0186], 1))
    air = text("SRS AIRBAG", 0.0026, "arialbd", mat="C_Dark").move(0, -0.0420, base + 0.0092)
    # The silver Y under it.
    c0 = offset(o, 0.0068)
    arch = c0[c0[:, 1] < -0.0285]
    arch = arch[np.argsort(np.arctan2(arch[:, 0], -arch[:, 1]))]
    lower = arch[np.abs(arch[:, 0]) > 0.030]
    leftp, rightp = lower[lower[:, 0] < 0], lower[lower[:, 0] > 0]
    outline = np.vstack([leftp, [(-0.0270, -0.0900), (-0.0300, -0.1530), (0.0300, -0.1530), (0.0270, -0.0900)], rightp, [(0.0800, -0.0285), (0.0500, -0.0400), (0.0, -0.0600), (-0.0500, -0.0400), (-0.0800, -0.0285)]])
    slot = rounded([(-0.0040, -0.1330), (0.0040, -0.1330), (0.0040, -0.0905), (-0.0040, -0.0905)], 0.0015, True, 4)
    spoke = plate(rounded(outline if area2(outline) > 0 else outline[::-1], 0.0035, True, 4), 0.010, 0.0020, [Hole(slot, 0.006, 0.0008, floor="C_Dark")], 0.008, mat="C_Silver").split(0.008)
    spoke = spoke.map(lambda q: q + np.stack([0 * q[:, 0], 0 * q[:, 0], -0.0185 + 0.0100 * smooth((-q[:, 1] - 0.080) / 0.07)], 1))
    collar = lathe(bent([(0.058, -0.085), (0.058, -0.040), (0.050, -0.030)], 0.006), 72, mat="C_Hard")
    for k in (30, 150):
        leather = leather.worn((0.167 * math.cos(math.radians(k)), 0.167 * math.sin(math.radians(k)), 0.012), 0.045, 1.0)
    return leather + Geo.join(seams) + cover + thread + badge + logo + air + spoke + collar


def column():
    """The shroud between the wheel and the instruments, both stalks."""
    o = rounded([(-0.052, -0.052), (0.052, -0.052), (0.064, -0.012), (0.056, 0.030), (-0.056, 0.030), (-0.064, -0.012)], [0.018, 0.018, 0.03, 0.018, 0.018, 0.03], True, 7)
    body = plate(o, 0.150, 0.0060, (), 0.012, arc=5, mat="C_Hard").move(0, 0, -0.045)
    seam = sweep(np.array([(-0.0650, -0.012, -0.050), (-0.0650, -0.012, -0.19)]), box2(0.0010, 0.0010, 0.0002), up=(1, 0, 0), mat="C_Dark") + sweep(np.array([(0.0650, -0.012, -0.050), (0.0650, -0.012, -0.19)]), box2(0.0010, 0.0010, 0.0002), up=(1, 0, 0), mat="C_Dark")
    made = body + seam
    for s, signs in ((-1, (("dip", -0.004), ("lamp", 0.012))), (1, (("wiper", -0.004), ("washer", 0.012)))):
        path = [(s * 0.050, 0.012, -0.072), (s * 0.075, 0.021, -0.070), (s * 0.100, 0.029, -0.067), (s * 0.168, 0.045, -0.060)]
        say = Geo.join([icon(n, 0.0055).move(q if s > 0 else -q, 0, 0) for n, q in signs])
        made += stalk(path, 0.0062, 0.052, 0.0098, 1.0, mat="C_Small", grip="C_Small", legend=say)
        made += lathe(bent([(0.0104, -0.0022), (0.0104, 0.0022)], 0.0004, 2), 48, mat="C_Tunnel").at(frame(np.array(path[2]) + unit(np.array(path[3]) - path[2]) * 0.0135, unit(np.array(path[3]) - path[2]), (0, 1, 0)))
    car.add("Cabin_Dash", made.at(W), 0.012)


# --- below the silver panel: hazard strip, climate dials, toggles, starter button ---------------------------------------------------------------------------------------------------
def stack():
    S = frame((0.0, 0.3650, -0.0430), (0, -0.970, 0.243))        # the stack's face, its middle
    top, foot = 0.0930, -0.0960
    half = 0.0890
    face = rect(-half, foot, half, top, 0.004)
    things, holes, geo = [], [], []
    # The clock's strip.
    bar = panel(FLAT, box2(0.1640, 0.0270, 0.0030), [box2(0.0250, 0.0200, 0.0025)], 0.0010, 0.006, 0.010, mat="C_Gloss")
    bar += (block(0.0244, 0.0194, 0.0030, 0.0022, 0.0010, dish=0.0006, mat="C_Haz") + icon("hazard", 0.0100).move(0, 0, 0.0025)).move(0, 0, -0.0010)
    for x, t in ((-0.0690, "H"), (-0.0690, "M")):
        bar += (block(0.0060, 0.0060, 0.0012, 0.0010, 0.0004, mat="C_Small") + text(t, 0.0022, "arialbd").move(0.0062, 0, 0.0002)).move(x, 0.0055 if t == "H" else -0.0055, 0)
    bar += text("PASSENGER", 0.0020, "arialbd").move(0.0460, 0.0045, 0.0001) + text("AIRBAG", 0.0020, "arialbd").move(0.0460, 0.0005, 0.0001)
    geo.append(bar.move(0, 0.0760, 0.0004))
    holes.append(Hole(moved2(box2(0.1646, 0.0276, 0.0033), 0, 0.0760), 0.010, 0.0008))
    # Three dials: a dark glass disc with a figure, a knob on its lower half.
    d = Picture(car, "climate", 0.186, 0.060, 2048, "#08080a", 0.16, 0.002)
    for x, big, small, sign in ((-0.0600, "21.5", "TEMP", None), (0.0, "AUTO", "", "fan"), (0.0600, "21.5", "TEMP", None)):
        d.words(big, x, 0.0165, 0.0050 if small else 0.0028, "#ff6a3c", "digital" if small else "arialbd", squeeze=0.85)
        if small:
            d.words(small, x, 0.0238, 0.0016, "#c9c6c0", "arialbd")
        for a in range(-60, 61, 12):
            k = math.radians(a)
            d.ticks(x, 0, 0.0262, 0.0272, [a], 0.0004, "#8d8a85")
    d.done(lit=(0.8, 0.8, 0.8))
    for i, (x, word) in enumerate(((-0.0600, "AUTO"), (0.0, "MODE"), (0.0600, "FRONT"))):
        c = circle(0.0282, 72, x, 0.0230)
        holes.append(Hole(c, 0.0060, 0.0010))
        geo.append(d.face(circle(0.0284, 60, x, 0.0)).move(0, 0.0230, -0.0022))
        k = knob(0.0172, 0.0150, 48, 0.0004, 0.0016, 0.94, None, 0.0, "C_Small", cap="C_Gloss").geo
        rim_ = lathe(bent([(0.0178, 0.0118), (0.0176, 0.0142), (0.0160, 0.0154), (0.0140, 0.0152)], 0.0008, 3), 72, mat="C_Silver")
        geo.append((k + rim_ + text(word, 0.0026, "arialbd").move(0, 0, 0.0153)).move(x, 0.0195, -0.0010))
    # Five toggles like a cockpit's, fins between them.
    for i, (word, sign) in enumerate((("OFF", None), ("DUAL", None), ("", "recirc"), ("A/C", None), ("", "rear"))):
        x = -0.0640 + 0.0320 * i
        lever = plate(rounded([(-0.0110, -0.0140), (0.0110, -0.0140), (0.0110, 0.0095), (-0.0110, 0.0095)], 0.0035, True, 4), 0.0075, 0.0022, mat="C_Small")
        tip = plate(rounded([(-0.0104, -0.0175), (0.0104, -0.0175), (0.0104, -0.0110), (-0.0104, -0.0110)], 0.0020, True, 4), 0.0060, 0.0018, mat="C_Silver").move(0, 0, 0.0006)
        say = (text(word, 0.0030, "arialbd") if word else icon(sign, 0.0046)).move(0, 0.0030, 0.0002)
        geo.append((lever + tip + say).turn(-16, (1, 0, 0)).move(x, -0.0220, 0.0105))
        holes.append(Hole(rect(x - 0.0128, -0.0400, x + 0.0128, -0.0085, 0.0025), 0.012, 0.0010, floor="C_Dark"))
    for i in range(6):
        fin = slab(rounded([(-0.004, -0.0170), (0.012, -0.0140), (0.0155, 0.0), (0.012, 0.0135), (-0.004, 0.0150)], 0.004, True, 5), -0.0011, 0.0011, 0.0008).mesh(0.0014, "C_Small")
        fin = thin(fin, 700).boxed()
        geo.append(fin.turn(-90, (0, 1, 0)).move(-0.0800 + 0.0320 * i, -0.0235, 0.0040))
    # The starter button, a pocket.
    geo.append((lathe(bent([(0.0230, -0.001), (0.0226, 0.0040), (0.0205, 0.0052), (0.0192, 0.0030)], 0.001, 3), 80, mat="C_Silver") + knob(0.0186, 0.0046, 0, 0, 0.0012, 1.0, None, 0, "C_Gloss").geo
                + text("ENGINE", 0.0023, "arialbd").move(0, 0.0055, 0.0047) + text("START", 0.0023, "arialbd").move(0, 0.0012, 0.0047) + text("STOP", 0.0023, "arialbd").move(0, -0.0031, 0.0047)).move(-0.0600, -0.0660, 0))
    holes.append(Hole(rect(-0.0260, -0.0850, 0.0500, -0.0500, 0.004), 0.055, 0.0015, floor="C_Dark", wall="C_Hard"))
    geo.append((lathe(bent([(0.0125, -0.0005), (0.0122, 0.0014), (0.0100, 0.0016)], 0.0005, 3), 60, mat="C_Small") + sheet2(circle(0.0101, 40), mat="C_Dark", z=0.0004)).move(0.0680, -0.0675, 0))
    body = panel(Plane(np.eye(4), [wave(0.0002, 0.08, 21)]), face, holes, 0.0015, 0.012, 0.010, mat="C_Hard")
    car.add("Cabin_Console", (body + Geo.join(geo)).at(S), 0.012)
    # The silver rails either side, the knee pads behind them with their red seam.
    for s_ in (-1, 1):
        path = [(s_ * 0.0985, 0.3860, 0.0500), (s_ * 0.1010, 0.3560, 0.0100), (s_ * 0.1000, 0.3380, -0.0600), (s_ * 0.0960, 0.3230, -0.1250), (s_ * 0.0950, 0.3180, -0.1600)]
        p = spline(np.array(path), 0.008)
        car.add("Cabin_Console", sweep(p, box2(0.0170, 0.0400, 0.0050, 5), up=(0, -1, 0.2), mat="C_Silver"), 0.012)
        side = loft([[(s_ * 0.112, 0.366 + 0.02 * k - 0.004, 0.0400 - 0.0 * k), (s_ * (0.113 + 0.004 * math.sin(k * 3)), 0.36 + 0.03 * k, -0.05), (s_ * 0.104, 0.335 + 0.055 * k, -0.20), (s_ * 0.112, 0.350 + 0.055 * k, -0.352)] for k in np.linspace(0, 3.4, 7)], [0, 0.03, 0.06, 0], 0.012, (s_ * 0.9, -0.3, 0.2))
        line = np.array([(0.012, 0.012), (0.012, side.V - 0.012)])
        fr = side.lifted(pad(side.whole(0.002, 0.008), 0.0030, 0.016), groove(line, 0.0010, 0.0016))
        car.add("Cabin_Console", panel(fr, side.whole(0.002, 0.008), (), 0.0030, 0.010, 0.012, mat="C_Pad") + stitches(fr, line + (0.005, 0), 0.0052, seed=5), 0.015)


# --- the console between the seats: shifter with its silver ring, handbrake, trays ----------------------------------------------------------------------------------------------------
def console():
    def sec(y):
        t = smooth((0.05 - y) / 0.45)
        w = 0.098 + 0.010 * math.sin(max(0, min(1, (0.33 - y) / 0.5)) * math.pi)
        z = float(np.interp(y, [-0.62, -0.40, -0.10, 0.10, 0.22, 0.34], [-0.085, -0.092, -0.120, -0.133, -0.136, -0.134]))
        return [(-w - 0.012, y, -0.36), (-w - 0.004, y, z - 0.05), (-w + 0.004, y, z + 0.002), (w - 0.004, y, z + 0.002), (w + 0.004, y, z - 0.05), (w + 0.012, y, -0.36)]
    s = loft([sec(y) for y in (0.36, 0.24, 0.12, 0.0, -0.15, -0.30, -0.45, -0.62)], [0, 0.03, 0.014, 0.014, 0.03, 0], 0.012, ABOVE)
    s = s.lifted(wave(0.0005, 0.2, 31))
    at = lambda x, y: s.drop([(x, y, 0.4)], (0, 0, -1))[0]
    ring_at = s.frame(*at(0.0, 0.185))
    if ring_at[1, 1] < 0:
        ring_at = shifted(ring_at, spin=180)
    hole = lambda pts: s.drop([(p[0], p[1], 0.4) for p in pts], (0, 0, -1))
    holes = [Hole(hole(circle(0.0660, 80, 0.0, 0.185)), 0.030, 0.002, floor="C_Dark"),
             Hole(hole(rect(-0.0050, -0.105, 0.0620, 0.010, 0.010)), 0.022, 0.003, floor="C_Rubber"),
             Hole(hole(rect(-0.0700, -0.400, 0.0700, -0.180, 0.030)), 0.080, 0.004, floor="C_Dark")]
    car.add("Cabin_Console", panel(s, s.whole(0.001, 0.006), holes, 0.003, 0.010, 0.014, mat="C_Skin"), 0.02)
    bowl = lathe(bent([(0.0880, -0.004), (0.0875, 0.0030), (0.0790, 0.0085), (0.0690, 0.0080), (0.0650, -0.002), (0.0640, -0.028)], [0, 0.003, 0.006, 0.004, 0.004, 0], 5), 140, mat="C_Silver")
    gaiter = boot(circle(0.0640, 96), 0.0150, 0.075, 4, 0.0060, seed=3, mat="C_Pad").move(0, 0, -0.022)
    sew = Geo.join([thread_along(np.array([(0.060 * c, 0.060 * d, -0.016), (0.044 * c, 0.044 * d, 0.004), (0.028 * c, 0.028 * d, 0.030), (0.0175 * c, 0.0175 * d, 0.052)]) + unit((c, d, 0.6)) * 0.0045, np.tile(unit((c, d, 0.6)), (4, 1)), 0.0052) for c, d in ((0.10, -0.995), (-0.10, -0.995))])
    lever = lathe(bent([(0.0120, 0.045), (0.0120, 0.062), (0.0135, 0.066), (0.0135, 0.072), (0.0105, 0.076)], 0.0015, 3), 48, mat="C_Chrome")
    knob_ = lathe(bent([(0.0125, 0.074), (0.0150, 0.080), (0.0180, 0.096), (0.0235, 0.118), (0.0232, 0.133), (0.0200, 0.139)], [0, 0.004, 0.02, 0.02, 0.006, 0], 5), 72, mat="C_Pad") + lathe(bent([(0.0202, 0.1385), (0.0195, 0.1408), (0.0, 0.1425)], [0, 0.0012, 0], 3), 72, mat="C_Silver")
    grid = ribbon([(-0.0085, 0.0062), (-0.0085, -0.0062)], 0.0009, mat="C_Dark") + ribbon([(0.0, 0.0062), (0.0, -0.0062)], 0.0009, mat="C_Dark") + ribbon([(0.0085, 0.0062), (0.0085, -0.0062)], 0.0009, mat="C_Dark") + ribbon([(-0.0085, 0.0), (0.0085, 0.0)], 0.0009, mat="C_Dark")
    grid += Geo.join([text(t, 0.0032, "arialbd", "C_Dark").move(x, y, 0) for t, x, y in (("1", -0.0085, 0.0088), ("2", -0.0085, -0.0088), ("3", 0.0, 0.0088), ("4", 0.0, -0.0088), ("5", 0.0085, 0.0088), ("6", 0.0085, -0.0088))])
    shift_ = (lever + knob_ + grid.move(0, 0, 0.1424)).move(0, 0, 0.0)
    car.add("Cabin_Console", (bowl + gaiter + sew + shift_).at(shifted(ring_at, nod=-4)), 0.012)
    # Two buttons in their silver tongue behind the ring.
    tongue = plate(rounded([(-0.040, -0.030), (0.040, -0.030), (0.048, 0.018), (-0.048, 0.018)], 0.008, True, 5), 0.006, 0.0018, mat="C_Silver")
    keys = Geo.join([button(0.0300, 0.0180, 0.0014, 0.0025, 0.0008, mat="C_Small", legend=text(t, 0.0026, "arialbd")).geo.move(x, -0.0085, 0.0002) for t, x in (("VSC SPORT", -0.0172), ("TRAC OFF", 0.0172))])
    q = s.frame(*at(0.0, 0.080), out=0.003)
    q = shifted(q, spin=180) if q[1, 1] < 0 else q
    car.add("Cabin_Console", (tongue + keys).at(q), 0.012)
    # The handbrake, at the driver's side.
    base, tip = np.array([-0.060, -0.200, -0.110]), np.array([-0.058, 0.030, -0.015])
    way = unit(tip - base)
    grip = [base + way * t for t in np.linspace(0.075, 0.232, 14)]
    car.add("Cabin_Console", pipe(np.array(grip), np.array([0.0125, 0.0140, 0.0148, 0.0150, 0.0150, 0.0150, 0.0150, 0.0150, 0.0150, 0.0150, 0.0148, 0.0145, 0.0138, 0.0122]), 28, up=(1, 0, 0), ends="round", mat="C_Pad")
            + pipe(np.array([tip - way * 0.012, tip + way * 0.004]), 0.0070, 24, up=(1, 0, 0), ends="round", mat="C_Chrome")
            + lathe(bent([(0.0142, -0.002), (0.0148, 0.0), (0.0140, 0.004)], 0.001, 3), 40, mat="C_Silver").at(frame(grip[-1], way, (1, 0, 0))), 0.012)
    gait = boot(rounded(np.array([(-0.022, -0.060), (0.022, -0.060), (0.022, 0.055), (-0.022, 0.055)]), 0.012, True, 6), 0.0150, 0.085, 4, 0.0050, (0.0, 0.050), 80, 9, "C_Pad")
    car.add("Cabin_Console", gait.at(frame((-0.060, -0.165, -0.124), (0, 0, 1), (0, 1, 0))), 0.012)
    sewn = np.array([base + way * t + np.array([0.0, -0.0, 0.0]) for t in np.linspace(0.082, 0.225, 30)])
    n = unit(np.cross(way, (1, 0, 0)))
    n = n if n[2] > 0 else -n
    car.add("Cabin_Console", thread_along(sewn + n * 0.0146, np.tile(n, (30, 1)), 0.0052), 0.012)


# --- the doors --------------------------------------------------------------------------------------------------------------------------------------------------------------
DY = np.array([-0.72, -0.47, -0.37, -0.27, -0.17, -0.07, 0.03, 0.13, 0.23, 0.33, 0.43, 0.53, 0.60])
DX = np.array([-0.728, -0.734, -0.738, -0.740, -0.742, -0.743, -0.744, -0.744, -0.744, -0.745, -0.746, -0.749, -0.752])
DZ = np.array([0.272, 0.263, 0.257, 0.251, 0.246, 0.241, 0.235, 0.230, 0.224, 0.219, 0.214, 0.210, 0.207])


def door():
    """The left door's card in the car's frame; the right one is its mirror image."""
    def sec(y):
        gx, gz = float(np.interp(y, DY, DX)), float(np.interp(y, DY, DZ))
        k = float(smooth((y - 0.24) / 0.16)) * 0.036             # beside the dashboard the card stands back
        a = float(smooth((y - 0.10) / 0.28))                     # the armrest runs out towards the front
        return [(gx + 0.004, y, gz - 0.004), (gx + 0.006, y, gz + 0.007), (gx + 0.024, y, gz + 0.009), (-0.679 - k, y, gz - 0.026), (-0.668 - k, y, 0.128), (-0.688 - k * 0.6, y, 0.112), (-0.692 - k * 0.4, y, 0.000),
                (-0.664 - k * 0.8 - 0.02 * a, y, -0.040), (-0.612 - k * 1.4 - 0.05 * a, y, -0.050), (-0.610 - k * 1.4 - 0.05 * a, y, -0.082), (-0.668 - k * 0.8, y, -0.118), (-0.682 - k * 0.6, y, -0.345)]
    s = loft([sec(y) for y in (0.590, 0.50, 0.42, 0.34, 0.26, 0.16, 0.04, -0.10, -0.26, -0.42, -0.58, -0.70)], [0, 0.003, 0.008, 0.024, 0.010, 0.008, 0.03, 0.02, 0.012, 0.014, 0.02, 0], 0.012, (0.0, 0.0, 0.3))
    find = lambda y, z, x=-0.670: s.find((x, y, z))
    v = lambda z, y=-0.1, x=-0.670: float(find(y, z, x)[1])
    u = lambda y, z=0.17: float(find(y, z)[0])
    lo, hi = sorted((v(0.1190), s.V if v(0.2) > v(0.1) else 0.0))
    up = v(0.2) > v(0.1)
    edge_ = 0.0015
    y0, y1, ym = u(0.588), u(-0.698), u(0.215)
    uu = lambda a, b: (min(a, b), max(a, b))
    made = Geo.join([])
    pads = []
    # The padded top, sewn along its front and its lower edge; the hard front piece; the insert; the lower card.
    a, b = uu(ym + (0.0005 if y1 > ym else -0.0005), y1)
    c, d = (v(0.1190) + 0.0005, s.V - edge_) if up else (edge_, v(0.1190) - 0.0005)
    o = rect(a, c, b, d, 0.004)
    low = c if up else d
    k = 1 if up else -1
    e = 1 if y1 > ym else -1
    line = np.array([(ym + e * 0.0085, d - 0.030 if up else c + 0.030), (ym + e * 0.0085, low + k * 0.0085), (y1 - e * 0.01, low + k * 0.0085)])
    line = bent(line, 0.012, 6)
    skin_ = s.lifted(pad(o, 0.0022, 0.012), groove(line, 0.0011, 0.0016), wave(0.0006, 0.2, 41))
    made += panel(skin_, o, (), 0.0025, 0.010, 0.012, mat="C_Skin") + stitches(skin_, line + (e * 0.0030, k * 0.0030), 0.0056, 0.0040, 0.0007, seed=6)
    a, b = uu(y0, ym - e * 0.0005)
    front = rect(a, c, b, d, 0.004)
    # The handle in its recess.
    hu, hv = find(0.300, 0.165, -0.690)
    recess = rounded(np.array([(hu - 0.060, hv - 0.020), (hu + 0.052, hv - 0.020), (hu + 0.060, hv + 0.018), (hu - 0.052, hv + 0.020)]), 0.012, True, 6)
    made += panel(s.lifted(wave(0.0004, 0.15, 42)), front, [Hole(recess, 0.024, 0.0030, floor="C_Tunnel", wall="C_Small")], 0.0025, 0.010, 0.012, mat="C_Hard")
    h = s.frame(hu, hv, out=-0.012)
    lever = slab(rounded([(-0.050, -0.0075), (0.020, -0.0085), (0.036, -0.006), (0.036, 0.006), (0.020, 0.0085), (-0.050, 0.0065)], 0.0055, True, 5), -0.002, 0.0055, 0.0024).mesh(0.0014, "C_Chrome")
    made += (lever.move(0.004, -0.004, 0.004) + block(0.020, 0.014, 0.009, 0.003, 0.0015, mat="C_Small").move(0.044, 0.006, -0.006)).at(h)
    # The insert of perforated leather and the pull.
    c2, d2 = (v(-0.030, x=-0.69) + 0.0005, v(0.1190) - 0.0005) if up else (v(0.1190) + 0.0005, v(-0.030, x=-0.69) - 0.0005)
    a, b = uu(y0, y1)
    o2 = rect(a, c2, b, d2, 0.004)
    made += panel(s.lifted(pad(o2, 0.0030, 0.020), wave(0.0006, 0.17, 43)), o2, (), 0.0025, 0.010, 0.013, mat="C_Perf")
    c3, d3 = (edge_, c2 - 0.0010) if up else (d2 + 0.0010, s.V - edge_)
    o3 = rect(a, c3, b, d3, 0.004)
    arm = v(-0.052, x=-0.62)
    switches = []
    for i, y in enumerate((0.055, 0.015, -0.025)):
        q = s.find((-0.640, y, -0.045))
        switches.append((rocker(0.0290, 0.0190, 6, 0.0035, 0.0010, legend=icon("lock" if i == 2 else "up", 0.0050), mat="C_Small"), q[0], q[1]))
    holes, geo = fit(s, switches)
    ring_c = find(0.420, -0.215, -0.700)
    holes.append(Hole(circle(0.0690, 72) + ring_c, 0.0020, 0.0008, floor="C_Net"))
    made += panel(s.lifted(wave(0.0005, 0.2, 44)), o3, holes, 0.0025, 0.010, 0.015, mat="C_Hard") + geo
    made += lathe(bent([(0.0760, -0.001), (0.0750, 0.0035), (0.0700, 0.0040), (0.0680, 0.0005)], 0.0012, 3), 96, mat="C_Silver").at(s.frame(*ring_c))
    # The pull: a slanting bar from the top pad down to the armrest.
    pts = np.array([(-0.690, 0.262, 0.108), (-0.655, 0.235, 0.098), (-0.632, 0.195, 0.045), (-0.628, 0.165, -0.010), (-0.640, 0.140, -0.052), (-0.668, 0.120, -0.075)])
    made += sweep(spline(pts, 0.006), box2(0.030, 0.017, 0.007, 5), up=(1, 0, 0.15), mat="C_Silver")
    made += sweep(spline(pts[1:5] + (0.0065, -0.004, 0.0), 0.006), box2(0.022, 0.012, 0.005, 5), up=(1, 0, 0.15), ends="round", mat="C_Pad")
    # The window's weather strip.
    ys = np.arange(-0.69, 0.531, 0.02)
    p = np.stack([np.interp(ys, DY, DX) + 0.0050, ys, np.interp(ys, DY, DZ) + 0.0060], 1)
    made += seal(p, (0.25, 0, 1), 0.0045, 0.010)
    return made


# --- the pillars, the lining, the header, the visors ------------------------------------------------------------------------------------------------------------------------------
PY = np.array([0.032, 0.082, 0.132, 0.182, 0.232, 0.282, 0.332, 0.382, 0.432, 0.482, 0.532, 0.582, 0.632])
PX = np.array([-0.622, -0.622, -0.635, -0.648, -0.660, -0.672, -0.684, -0.695, -0.704, -0.714, -0.720, -0.721, -0.700])
PZ = np.array([0.543, 0.531, 0.505, 0.476, 0.446, 0.416, 0.386, 0.355, 0.325, 0.294, 0.266, 0.241, 0.233])


def pillar():
    rows = []
    for y in np.arange(0.62, 0.034, -0.045):
        x, z = float(np.interp(y, PY, PX)), float(np.interp(y, PY, PZ))
        inn = x + 0.056
        g = car.shell.glass_over(inn, y, 0.1)
        g = z + 0.012 if g is None else g
        fx, fz = float(np.interp(y, DY, DX)), float(np.interp(y, DY, DZ))
        way = unit((fx - x, fz - z)) if z - fz > 0.03 else np.array([-0.5, -0.86])
        d = np.array([x, z]) + way * min(0.050, max(z - fz, 0.02) + 0.01)
        rows.append([(inn, y, g - 0.0045), (inn - 0.001, y, g - 0.0230), (x + 0.0235, y, z - 0.0520), (d[0] + 0.0075, y, d[1] - 0.004), (d[0] + 0.0030, y, d[1])])
    s = loft(rows, [0, 0.014, 0.020, 0.004, 0], 0.010, (-0.2, -0.3, 0.3))
    s = s.lifted(wave(0.0005, 0.18, 51))
    made = panel(s, s.whole(0.001, 0.003), (), 0.0015, 0.006, 0.012, mat="C_Pillar")
    # The rubber the frameless window shuts against.
    p = np.array([(r[4][0] - 0.001, r[4][1], r[4][2]) for r in rows])
    made += seal(evenly(spline(p, 0.02), 0.02), (0.55, -0.2, -0.75), 0.0060, 0.008)
    f = s.frame(*s.find((rows[9][2][0], rows[9][2][1], rows[9][2][2])))
    return made


def roof():
    # The lining, from the header to behind the seats.
    ahead = lambda a: np.interp(np.abs(a), [0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6], [0.103, 0.101, 0.094, 0.083, 0.071, 0.059, 0.050])
    G = np.stack(np.meshgrid(np.linspace(-0.540, 0.540, 31), np.linspace(0, 1, 25), indexing="ij"), -1)
    G[..., 1] = (ahead(G[..., 0]) - 0.078) * (1 - G[..., 1]) - 0.780 * G[..., 1]    # it begins under the header's rear edge
    G = np.concatenate([G, np.full(G.shape[:2] + (1,), 0.44)], -1)
    s = car.shell.lining(G, (0, 0, 1), 0.012, toward=(0, -0.2, 0.0))
    s = s.lifted(wave(0.0012, 0.25, 61))
    car.add("Cabin_Roof", s.sheet(0.028, "C_Lining"), 0.035)
    # The header: a padded lip from the glass back over the lining's front edge.
    rows = []
    for x in np.linspace(-0.600, 0.600, 25):
        a = abs(x)
        ye, ze = float(np.interp(a, [0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6], [0.103, 0.101, 0.094, 0.083, 0.071, 0.059, 0.050])), float(np.interp(a, [0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6], [0.579, 0.578, 0.576, 0.572, 0.567, 0.560, 0.544]))
        g = car.shell.glass_over(x, ye + 0.027, 0.3)
        g = ze - 0.013 if g is None else g
        rows.append([(x, ye + 0.027, g - 0.0035), (x, ye + 0.020, g - 0.0110), (x, ye - 0.022, ze - 0.0215), (x, ye - 0.080, ze - 0.0225), (x, ye - 0.094, ze - 0.0040)])
    h = loft(rows, [0, 0.005, 0.030, 0.010, 0], 0.012, (0, -0.4, 0.2)).lifted(wave(0.0006, 0.2, 62))
    car.add("Cabin_Roof", panel(h, h.whole(0.001, 0.003), (), 0.0015, 0.004, 0.014, mat="C_Lining"), 0.02)
    # Along the side windows: the rail's trim and its rubber.
    for s_ in (-1, 1):
        rows = []
        for y in np.linspace(0.075, -0.760, 18):
            x = float(np.interp(y, [-0.77, -0.47, -0.27, -0.12, 0.03, 0.08], [-0.598, -0.603, -0.607, -0.614, -0.630, -0.624]))
            z = float(np.interp(y, [-0.77, -0.47, -0.27, -0.12, 0.03, 0.08], [0.552, 0.570, 0.576, 0.568, 0.538, 0.531]))
            rows.append([(s_ * (x + 0.110), y, z + 0.004 + 0.006 * smooth((0.03 - y) / 0.2)), (s_ * (x + 0.055), y, z - 0.0140), (s_ * (x + 0.006), y, z - 0.0400), (s_ * (x - 0.004), y, z - 0.0360)])
        r = loft(rows, [0, 0.030, 0.006, 0], 0.012, (0, -0.3, 0.2)).lifted(wave(0.0005, 0.2, 63))
        car.add("Cabin_Roof", panel(r, r.whole(0.001, 0.003), (), 0.0015, 0.004, 0.014, mat="C_Lining"), 0.02)
        p = np.array([q[3] for q in rows]) + (s_ * 0.001, 0, -0.001)
        car.add("Cabin_Roof", seal(p, (-s_ * 0.55, 0, -0.8), 0.0060, 0.008), 0.02)
    # The lamp's console in the middle.
    f = frame((0.0, -0.020, 0.5460), (0, -0.02, -1), (0, 1, 0))
    o = box2(0.150, 0.110, 0.022, 8)
    lamp = panel(Plane(np.eye(4), [pad(o, 0.010, 0.030)]), o, [Hole(moved2(box2(0.044, 0.030, 0.006), s_ * 0.042, 0.010), 0.004, 0.001) for s_ in (-1, 1)], 0.003, 0.010, 0.010, mat="C_Pillar")
    lens = Geo.join([block(0.043, 0.029, 0.004, 0.006, 0.002, crown=0.001, mat="C_Lens").move(s_ * 0.042, 0.010, 0.0062) for s_ in (-1, 1)]) + Geo.join([button(0.020, 0.010, 0.002, 0.002, mat="C_Small", legend=icon("lamp", 0.005)).geo.move(s_ * 0.042, -0.026, 0.0085) for s_ in (-1, 1)])
    car.add("Cabin_Roof", (lamp + lens).at(f), 0.015)
    for s_ in (-1, 1):                                       # the visors, folded up behind the header
        visor_under(car, "Cabin_Roof", s_ * 0.112, s_ * 0.462, -0.150, -0.002, 0.016, seed=25 + s_)


def mirror_arm(path, r, socket, mat="C_Small"):
    """The stalk behind the mirror (mirror's face coordinates): a smooth tube whose cross-section turns about the car's cross axis, which the way never runs along, with a socket at the housing.
    (The library's own stem takes the face's z for its upright, along which the stalk leaves the housing: its section tips over there and the tube crosses itself.)"""
    p = spline(np.asarray(path, float), 0.0025)
    k = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
    k = k / k[-1]
    thick = r * (1 + 0.55 * np.clip(1 - k / 0.22, 0, 1) ** 2 + 0.45 * np.clip((k - 0.80) / 0.20, 0, 1) ** 2)
    way = unit(p[2] - p[0])
    cup = lathe(bent([(socket, 0.006), (socket, -0.0030), (socket * 0.86, -0.0075), (r * 1.4, -0.0110)][::-1], 0.0025, 5), 40, mat=mat).at(frame(p[0], -way, (0, 1, 0)))
    return pipe(p, thick, 28, up=(1, 0, 0), mat=mat) + cup


def cut_by(P, T, n, d):
    """Triangles cut by a plane: what lies at n . p >= d stays, with a straight edge."""
    out, new, base = [], [], len(P)
    side = P @ np.asarray(n, float) - d
    for t in T:
        k = side[t] >= 0
        if k.all():
            out.append(t)
        elif k.any():
            ring = []
            for a, b in zip(t, np.roll(t, -1)):
                if side[a] >= 0:
                    ring.append(a)
                if (side[a] >= 0) != (side[b] >= 0):
                    f = side[a] / (side[a] - side[b])
                    new.append(P[a] + (P[b] - P[a]) * f)
                    ring.append(base + len(new) - 1)
            out += [np.array([ring[0], ring[i], ring[i + 1]]) for i in range(1, len(ring) - 1)]
    return (np.vstack([P, new]) if new else P), np.array(out)


def outer_arms():
    """The outer mirrors' arms: the old model parts its paint and its black there triangle by triangle, a zigzag in the driver's view. A black plastic skin over the arm and the frame that faces the driver,
    0.8 mm proud, its edges cut straight as the real cap's parting line."""
    tri, node, mat, _ = car._old
    mid = tri.mean(1)
    names = np.array(car._names)
    made = Geo.join([])
    for s_ in (-1, 1):
        a = mid[:, 0] * s_
        g = (names[node] == "Object_12") & np.char.startswith(mat.astype(str), "GLP_") & (a > 0.770) & (a < 1.05) & (mid[:, 1] > 0.44) & (mid[:, 1] < 0.64) & (mid[:, 2] > 0.183) & (mid[:, 2] < 0.37)
        q = tri[g].reshape(-1, 3)
        _, first, inv = np.unique(np.round(q / 5e-5).astype(np.int64), axis=0, return_index=True, return_inverse=True)
        P, T = q[first], inv.reshape(-1, 3)
        T = T[(T[:, 0] != T[:, 1]) & (T[:, 1] != T[:, 2]) & (T[:, 0] != T[:, 2])]
        label = np.arange(len(P))                                 # the pieces that hang together with the arm's middle
        while True:
            m, new = label[T].min(1), label.copy()
            for k in range(3):
                np.minimum.at(new, T[:, k], m)
            if (new == label).all():
                break
            label = new
        near = np.linalg.norm(P - (s_ * 0.819, 0.487, 0.262), axis=1)
        keep = np.unique(label[near < 0.022])
        T = T[np.isin(label[T[:, 0]], keep)]
        print("[cabin] outer arm", s_, len(T), "triangles", P[T].reshape(-1, 3).min(0).round(3).tolist(), P[T].reshape(-1, 3).max(0).round(3).tolist())
        n = np.zeros_like(P)
        fn = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])
        for k in range(3):
            np.add.at(n, T[:, k], fn)
        P = P + unit(np.where(np.linalg.norm(n, axis=1, keepdims=True) > 1e-12, n, (0, -1.0, 0))) * 0.0008
        P, T = cut_by(P, T, (s_ * 0.6, 0, 1.0), 0.686)              # the door's own skin, into which the arm runs, stays as it is
        Pa, Ta = cut_by(P, T, (s_ * -1.0, 0, -0.25), -0.9135)
        Pb, Tb = cut_by(P, T, (s_ * 1.0, 0, 0.25), 0.9135)
        Pb, Tb = cut_by(Pb, Tb, (0, -1.0, 0), -0.4790)
        for p_, t_ in ((Pa, Ta), (Pb, Tb)):
            if len(t_):
                used, t_ = np.unique(t_, return_inverse=True)
                made += Geo(p_[used], t_.reshape(-1, 3), mat="C_Small").boxed()
    return made


def rear_mirror():
    at = np.array([-0.012, 0.225, 0.4660])
    M = frame(at, unit(car.eye - at) + unit((0, -1, 0.02)))
    foot = np.array([0.0, 0.262, 0])
    foot[2] = car.shell.glass_over(foot[0], foot[1]) - 0.0005
    q = into(M, foot + (0, -0.006, -0.020))
    shape = box2(0.236, 0.0680, 0.0170, 8) * (1, 1)
    shape = np.stack([shape[:, 0], shape[:, 1] * (1 - 0.10 * (shape[:, 0] / 0.118) ** 2)], 1)
    body, glass = mirror(shape, 0.030, 0.0045, 0.0018, mat="C_Small")
    body += mirror_arm([(0.0, 0.004, -0.024), (0.0, 0.009, -0.040), (0.5 * q[0], 0.5 * (0.012 + q[1]), 0.5 * (-0.048 + q[2]) - 0.004), tuple(q)], 0.0060, 0.0120)
    slope = np.array([0, 0.898, -0.440])
    down = unit(np.cross((1, 0, 0), slope))
    down = down if down[2] < 0 else -down
    wedge = taper(box2(0.040, 0.052, 0.010, 5), box2(0.022, 0.024, 0.006, 5), 0.020, 0.003, mat="C_Small").at(frame(foot, down, -slope))
    lever = plate(box2(0.014, 0.018, 0.004), 0.0060, 0.0018, mat="C_Small").at(shifted(M, 0.0, -0.0370, -0.012, nod=10))
    car.add("Cabin_Mirror", body.at(M) + wedge + lever, 0.01)
    car.glass(shifted(M, z=0.0002), glass)


# --- the seats, the floor -----------------------------------------------------------------------------------------------------------------------------------------------------------
def seat(x0, lean):
    """A sports seat: cushion, back, headrest; black leather sides, cloth middle, red seams."""
    def across(y, z, w, side, up=UP, back=0.0):
        """Corners from side to side at one place along the cushion: up is the cushion's normal."""
        pts = [(-w - 0.018, -0.085), (-w - 0.010, side - 0.012), (-w + 0.030, side + 0.004), (-0.158, 0.012), (0.0, 0.0), (0.158, 0.012), (w - 0.030, side + 0.004), (w + 0.010, side - 0.012), (w + 0.018, -0.085)]
        return [np.array([a, y, z]) + np.asarray(up) * b for a, b in pts]
    rad = [0, 0.030, 0.026, 0.040, 0.2, 0.040, 0.026, 0.030, 0]
    # Cushion.
    rows = [across(y, z, w, b, unit((0, n, 1))) for y, z, w, b, n in ((0.150, -0.205, 0.215, 0.016, 1.8), (0.140, -0.150, 0.222, 0.030, 0.8), (0.090, -0.122, 0.232, 0.046, 0.0), (-0.02, -0.126, 0.240, 0.060, -0.05), (-0.16, -0.150, 0.244, 0.066, -0.12),
                                                                      (-0.30, -0.178, 0.246, 0.066, -0.10), (-0.40, -0.190, 0.246, 0.060, 0.0))]
    c = loft(rows, rad, 0.012, (0, 0.1, 2.0))
    # Back.
    d = np.array([0, -math.sin(math.radians(lean)), math.cos(math.radians(lean))])
    n = np.array([0, d[2], -d[1]])
    foot = np.array([0, -0.340, -0.165])
    rows = []
    for t, w, b in ((0.02, 0.235, 0.050), (0.10, 0.240, 0.070), (0.22, 0.244, 0.082), (0.34, 0.240, 0.076), (0.44, 0.226, 0.054), (0.52, 0.196, 0.034), (0.575, 0.160, 0.012), (0.590, 0.150, -0.030), (0.560, 0.150, -0.110)):
        p = foot + d * t
        rows.append([np.array([a, p[1], p[2]]) + n * h for a, h in [(-w - 0.018, -0.095), (-w - 0.010, b - 0.012), (-w + 0.030, b + 0.004), (-0.150 * min(1, w / 0.22), 0.014), (0.0, 0.0), (0.150 * min(1, w / 0.22), 0.014), (w - 0.030, b + 0.004), (w + 0.010, b - 0.012), (w + 0.018, -0.095)]])
    b_ = loft(rows, rad, 0.012, (0, 1.0, 0.6))
    out = Geo.join([])
    for s, tag in ((c, 0), (b_, 1)):
        vs = [float(s.find((xx, *(rows[3][4][1:] if tag else (-0.02, -0.126))))[1]) for xx in (-0.150, 0.150)]
        lo, hi = min(vs), max(vs)
        m = 0.004
        mid = rect(m, lo + 0.0004, s.U - m, hi - 0.0004, 0.005)
        for o, mat in ((mid, "C_Cloth"), (rect(m, m, s.U - m, lo - 0.0004, 0.005), "C_Leather"), (rect(m, hi + 0.0004, s.U - m, s.V - m, 0.005), "C_Leather")):
            lifts = [pad(o, 0.006, 0.030), wave(0.0018, 0.14, 71 + tag)]
            seams = []
            if mat == "C_Leather":
                e = (lo - 0.0070) if o[:, 1].max() < lo else (hi + 0.0070)
                line = np.array([(0.03, e), (s.U - 0.03, e)])
                lifts.append(groove(line, 0.0012, 0.002))
                seams = [line]
            else:
                lifts += [groove(np.array([(s.U * k, lo + 0.004), (s.U * k, hi - 0.004)]), 0.0030, 0.006) for k in ((0.42, 0.72) if tag == 0 else (0.30, 0.55, 0.78))]
            q = s.lifted(*lifts)
            out += panel(q, o, (), 0.004, 0.012, 0.021, arc=3, mat=mat)
            for line in seams:
                out += stitches(q, line, 0.0085, 0.0062, 0.0009, 0.0 if tag else 0.006, seed=8)
    # Headrest: a soft block on the back's upper end.
    top = foot + d * 0.655 - n * 0.030
    head = bar(0.250, 0.165, 0.085, 0.034).melt(bar(0.180, 0.10, 0.10, 0.030, (0, -0.06, -0.01)), 0.02)
    out += head.mesh(0.011, "C_Leather").at(frame(top, n, d))
    out += Geo.join([pipe(np.array([foot + d * 0.54 - n * 0.045 + (xx, 0, 0), foot + d * 0.62 - n * 0.045 + (xx, 0, 0)]), 0.0065, 16, mat="C_Chrome") for xx in (-0.055, 0.055)])
    # What closes it below and behind.
    shell_ = loft([[foot + d * t - n * h + (a, 0, 0) for a, h in ((-0.250, 0.085), (-0.235, 0.120), (0.0, 0.135), (0.235, 0.120), (0.250, 0.085))] for t in (0.0, 0.15, 0.32, 0.46, 0.56)], [0, 0.03, 0.2, 0.03, 0], 0.03, (0, -2, 0.2))
    out += shell_.sheet(0.03, "C_Hard")
    base = loft([[(a, y, z) for a, z in ((-0.262, -0.20), (-0.258, -0.27), (-0.235, -0.335))] for y in (0.13, -0.1, -0.33, -0.46)], [0, 0.02, 0], 0.03, (-2, 0, -0.1))
    out += base.sheet(0.03, "C_Hard") + base.sheet(0.03, "C_Hard").mirror(0)
    front = loft([[(a, 0.098, -0.195), (a, 0.075, -0.335)] for a in (-0.24, 0.0, 0.24)], 0.004, 0.03, (0, 2, -0.2))
    out += front.sheet(0.03, "C_Hard")
    return out.move(x0, 0, 0)


def floor():
    z = -0.352
    for s_ in (-1, 1):
        # Footwell: floor, toe board, the tunnel's side is the console's.
        prof = [(-0.75, z), (0.36, z), (0.52, z + 0.055), (0.592, z + 0.26), (0.598, -0.06)]
        w = loft([[(s_ * a, y, zz) for y, zz in prof] for a in (0.105, 0.30, 0.50, 0.66)], [0, 0.05, 0.05, 0.03, 0], 0.03, (s_ * 0.35, -1.0, 1.5)).lifted(wave(0.0020, 0.16, 81))
        car.add("Cabin_Floor", w.sheet(0.02, "C_Carpet"), 0.03)
        sill = loft([[(s_ * 0.655, y, z - 0.005), (s_ * 0.672, y, z + 0.090), (s_ * 0.760, y, z + 0.105)] for y in (0.58, 0.2, -0.2, -0.75)], [0, 0.02, 0], 0.03, (0, -0.2, 1.0))
        car.add("Cabin_Floor", sill.sheet(0.02, "C_Hard"), 0.03)
        o = w.drop([(s_ * a, y, 0.2) for a, y in ((0.150, 0.400), (0.150, -0.120), (0.600, -0.120), (0.620, 0.340), (0.540, 0.400))], (0, 0, -1))
        o = rounded(o if area2(o) > 0 else o[::-1], 0.035, True, 7)
        car.add("Cabin_Floor", panel(w.lifted(wave(0.0020, 0.14, 84), Lift(lambda uv: np.full(len(uv), 0.0070))), o, (), 0.0030, 0.007, 0.022, mat="C_Carpet"))
        kick = loft([[(s_ * 0.752, y, 0.205), (s_ * 0.742, y, 0.06), (s_ * 0.712, y, -0.16), (s_ * 0.668, y, -0.345)] for y in (0.575, 0.60, 0.70)], [0, 0.05, 0.05, 0], 0.02, (0, 0, 0.0))
        car.add("Cabin_Floor", kick.sheet(0.02, "C_Hard"), 0.03)
        shut = loft([[(s_ * a, 0.598 - 0.012 * k, z_) for a in (0.655, 0.700, 0.758)] for k, z_ in ((0, 0.215), (0, 0.0), (0, -0.2), (0, -0.345))], [0, 0.01, 0], 0.02, (0, -1.0, 0.0))
        car.add("Cabin_Floor", shut.sheet(0.02, "C_Hard"), 0.03)
        # The old body's tunnel is wider than the console and coarse: carpet over what stands out beside it.
        over = np.array([[(s_ * x, y, -0.050) for x in np.linspace(0.094, 0.290, 15)] for y in np.linspace(-0.400, 0.450, 44)])
        hump = car.shell.lining(over, (0, 0, -1), 0.008, "body", 0.32, 2, (s_ * 0.30, 0.0, 0.50))
        car.add("Cabin_Floor", hump.lifted(wave(0.0012, 0.09, 85)).sheet(0.014, "C_Carpet"), 0.03)
    # The rear: bench and shelf, plain shapes that close the view back.
    bench = loft([[(x, -0.62, -0.33), (x, -0.66, -0.12), (x, -0.98, -0.15), (x, -1.16, 0.24), (x, -1.50, 0.265)] for x in (-0.62, -0.3, 0.0, 0.3, 0.62)], [0, 0.04, 0.05, 0.05, 0], 0.03, ABOVE).lifted(wave(0.003, 0.25, 83))
    car.add("Cabin_Floor", bench.sheet(0.025, "C_Leather"), 0.03)
    # Pedals: drilled aluminium.
    for x, w, h, y, zz in ((X - 0.115, 0.055, 0.060, 0.470, -0.205), (X - 0.010, 0.062, 0.060, 0.470, -0.205), (X + 0.105, 0.046, 0.115, 0.480, -0.225)):
        dots = [Hole(circle(0.0045, 16, a, b), 0.003, 0.0008) for a in (-0.013, 0.013) for b in np.arange(-h / 2 + 0.015, h / 2 - 0.010, 0.018)]
        car.add("Cabin_Floor", plate(box2(w, h, 0.010, 5), 0.006, 0.0018, dots, mat="C_Silver").at(frame((x, y, zz), (0, -0.80, 0.60))) + pipe(np.array([(x, y + 0.004, zz), (x, y + 0.055, zz + 0.10), (x, y + 0.075, zz + 0.20)]), 0.007, 12, mat="C_Hard"), 0.03)


car.material("C_Net", "carbon", 0.6, rough=1.6)
car.material("C_Haz", "plain", (0.42, 0.018, 0.012), rough=0.45)
car.material("C_Lens", "plain", (0.55, 0.55, 0.53), rough=0.35)
face_parts()
middle_vent()
instruments(hood())
column()
car.steering(W, wheel())
if "stage1" not in sys.argv:
    stack()
    console()
    left = door()
    car.add("Cabin_Door_L", left, 0.02)
    car.add("Cabin_Door_R", left.mirror(0), 0.02)
    post = pillar()
    car.add("Cabin_Roof", post + post.mirror(0), 0.015)
    roof()
    rear_mirror()
    car.add("Cabin_Mirror", outer_arms())
    for x0 in (X, -X):
        car.add("Cabin_Seats", seat(x0, 21), 0.03)
    floor()
car.sees({"revs": (F, 0.043), "speed": (shifted(F, *LEFT), 0.037), "fuel": (shifted(F, *FUEL_AT), 0.018), "water": (shifted(F, *WATER_AT), 0.018)})
if "slice" in sys.argv:
    car.slice(x=X, name="new", low=(-0.75, -0.45), high=(0.95, 0.65))
    car.slice(y=0.10, name="new_doors", low=(-0.95, -0.45), high=(0.95, 0.65))
    car.slice(z=0.20, name="new_plan", low=(-0.95, -0.8), high=(0.95, 0.9))
for name, size in {"Cabin_Dash": 0.017, "Cabin_Console": 0.022, "Cabin_Door_L": 0.026, "Cabin_Door_R": 0.026, "Cabin_Seats": 0.039, "Cabin_Roof": 0.034, "Cabin_Floor": 0.04}.items():
    if name in car.nodes:
        car.nodes[name]["size"] = size                          # add() keeps the smallest size of all pieces, which makes the plain ones needlessly fine
car.finish(occlusion=not QUICK, to=TO)
