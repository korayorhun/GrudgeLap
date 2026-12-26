"""The fleet car's cabin (Mercedes E-Class W212 after its facelift, almond and mocha, burr walnut): the old model's shapes, its facets made round, with surfaces; new instruments, screen, clock,
light and start switches, mirror. The keys keep the old model's legends (surface fleet_keys, made with the walnut by cabin_fleet_paint.py).

blender --background --factory-startup --python cabin_fleet.py [-- quick]     (quick: no occlusion)"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cabin_lib import *  # noqa: E402,F403
from cabin_old import Old, border, flat_map, lip, outer, parts_by, pick, pictured, right_way_round, round_off, said, smooth_box, thin, two_sided  # noqa: E402

QUICK = "quick" in sys.argv
add_surfaces({"fleet_burl": {"base": "Textures/fleet_burl_BC.jpg", "orm": "Textures/fleet_burl_ORM.jpg", "normal": "Textures/fleet_burl_N.jpg", "metres": 0.36, "mean": 1.0},
              "fleet_keys": {"base": "Textures/fleet_keys_BC.jpg", "orm": "Textures/fleet_keys_ORM.jpg", "normal": "Textures/fleet_keys_N.jpg", "metres": 1.0, "mean": 1.0}})
car = start("fleet")
old = Old(car)                                                            # its parts by number: work/whole.txt
right_way_round(old, ((-0.36, -0.50, 0.45), (0.36, -0.50, 0.45), (0, -0.15, 0.40), (0, 0.05, 0.25), (-0.36, 0.02, 0.30), (-0.45, 0.15, 0.10), (0.35, 0.05, 0.0), (-0.36, 0.1, -0.2), (0, -0.9, 0.35), (0.4, -0.95, 0.1), (-0.4, -0.95, 0.1), (0.0, 0.0, 0.05)))
car.drop(node="^mesh_(Body|DoorFL|DoorFR|DoorRL|DoorRR|SteeringWheel|Gauge_[A-Za-z]+|Pedal[_0-9]+)_mat_(salon|inside_panel|inside_gauges|leather)_0$")
car.drop(node="^mesh_Body_mat_rubber_0$", low=(-0.80, -1.75, -0.40), high=(0.80, 0.42, 0.69))
car.drop(node="^mesh_(Body|DoorFL|DoorFR|DoorRL|DoorRR)_mat_body_0$", material="GLP_Lining", low=(-0.90, -1.2, 0.10), high=(0.90, 0.51, 0.76))

car.seat(eye=(-0.36, -0.53, 0.475), fov=54, drop=0.6)                     # the rim stands 5.7 degrees under the eye: the road is open from 11.5 m on the level (fleet/work/fit.py)
BACK_, UP_ = -0.050, 0.045                                                # the wheel stands so much nearer and higher than the old one: its rim hid the upper third of the dials

MOCHA, ALMOND = (0.046, 0.036, 0.029), (0.375, 0.285, 0.200)
car.material("C_Top", "softskin", MOCHA, rough=1.05)
car.material("C_Low", "softskin", ALMOND, rough=1.05)
car.material("C_Hide", "leather_fine", (0.385, 0.290, 0.200))
car.material("C_Seat", "leather_seat", (0.395, 0.300, 0.210), bump=0.6)
# Its lacquer mirrors the side window's sky: at the engine's usual half of specular that laid an even violet over the panel before the passenger, while the driver's stayed red-brown.
car.material("C_Burl", "fleet_burl", (0.96, 0.96, 0.96), specular=0.16)
car.material("C_Satin", "metal_satin", (0.405, 0.40, 0.385), rough=0.72, metal=0.9)
car.material("C_Gloss", "gloss_black", 0.028, rough=1.2)
car.material("C_Small", "plastic_fine", 0.033, rough=0.95, bump=0.4)
car.material("C_Wheel", "leather_wheel", (0.040, 0.032, 0.027))
car.material("C_Thread", "thread", (0.075, 0.058, 0.045))
car.material("C_Lining", "lining_cloth", (0.50, 0.455, 0.385))
car.material("C_Visor", "plastic_fine", (0.47, 0.425, 0.355), bump=0.5)
car.material("C_Carpet", "carpet", (0.115, 0.086, 0.062))
car.material("C_Keys", "fleet_keys", 1.0, lit=0.5)
car.material("C_Lens", "fleet_keys", 0.55, rough=1.0)                        # the reading lamp's lens, off: no legend that shines with the dials
car.material("C_Hand", "plain", (0.80, 0.095, 0.022), rough=0.5, lit=(0.9, 0.25, 0.10))

_add = car.add
def add(node, geo, size=0.015, angle=42.0):
    """car.add with the fineness of each piece its own (the library takes a node's finest for all of it); says what a dear piece costs."""
    geo = geo.sound().split(size)
    if len(geo.T) > 15000:
        log(f"  {node} {geo.names[:3]}: {len(geo.T)} triangles")
    _add(node, geo, 1.0, angle)
car.add = add


def take(*numbers, mat, k=2, angle=35.0, shift=0.0, turn=0.0, where=None):
    """Old parts made round, with the box map; every piece its own cut of the tile."""
    return smooth_box(round_off(old.part(*numbers, mat=mat, where=where), k, angle), turn, least=0.35).shift_uv(0.137 * shift, 0.081 * shift)


def keys(*numbers):
    return pictured(car, old, *numbers, mat="C_Keys").aged(0.3, 0.0)


def painted(material, g):
    """The colour of the old model's picture in the middle of every triangle of a pictured() Geo."""
    from cabin_lib import MODELS
    from prepare_car_model import load
    doc, blob = load(f"{MODELS}/{car.key}.glb")
    m = next(m for m in doc["materials"] if m["name"] == material)
    im = doc["images"][doc["textures"][m["pbrMetallicRoughness"]["baseColorTexture"]["index"]]["source"]]
    view = doc["bufferViews"][im["bufferView"]]
    path = os.path.join(car.work, f"old_{material}." + im["mimeType"].split("/")[1])
    open(path, "wb").write(blob[view.get("byteOffset", 0):view.get("byteOffset", 0) + view["byteLength"]])
    picture = bpy.data.images.load(path)
    w, h = picture.size
    px = np.array(picture.pixels[:]).reshape(h, w, -1)[::-1, :, :3]
    uv = g.UV[g.T].mean(1) % 1.0
    return px[np.minimum((uv[:, 1] * h).astype(int), h - 1), np.minimum((uv[:, 0] * w).astype(int), w - 1)]


def face_of(c, out=(0, -1, 0.3), up=(0, 0, 1)):
    """The middle and the frame of a flat old part."""
    v = old.V[np.unique(old.T[old.comp == c])]
    n = np.linalg.svd(v - v.mean(0), full_matrices=False)[2][2]
    n = n if n @ np.asarray(out, float) > 0 else -n
    f = frame(v.mean(0), n, up)
    q = into(f, v)
    return shifted(f, *(0.5 * (q.min(0) + q.max(0)))[:2], q[:, 2].max()), np.ptp(q, axis=0)


def bright_line(node, numbers, places, start_, toward, low, high, side=(0, 0, 1)):
    """The thin bright strip along the upper edge of a walnut piece: at every place the highest point that a ray along `toward` still finds the wood at."""
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    tris = numbers if isinstance(numbers, Geo) else None
    tree = BVHTree.FromPolygons(*((tris.P.tolist(), tris.T.tolist()) if tris is not None else (old.V.tolist(), old.T[np.isin(old.comp, numbers)].tolist())))
    P = []
    for x in places:
        at = lambda z: tree.ray_cast(Vector(start_(x, z)), Vector(toward))[0]
        zs = [z for z in np.linspace(low, high, 80) if at(z) is not None]
        if not zs:
            continue
        a, b = zs[-1], zs[-1] + (high - low) / 79
        for _ in range(12):
            m = 0.5 * (a + b)
            a, b = (m, b) if at(m) is not None else (a, m)
        P.append(np.array(at(a)))
    P = np.array(P)
    for _ in range(3):
        P[1:-1] = 0.5 * P[1:-1] + 0.25 * (P[:-2] + P[2:])
    line = spline(P, 0.010)
    car.add(node, sweep(line - np.asarray(toward, float) * 0.0008, circle(1.0, 10) * (0.0013, 0.0017), up=side, ends="round", mat="C_Satin"), 0.03)
    log(f"bright line {node}: {len(P)} places, z {P[:, 2].min():.3f} to {P[:, 2].max():.3f}")


# --- the dashboard ------------------------------------------------------------------------------------------------------------------------------------------------------------
def dash():
    car.add("Cabin_Dash", take(513, mat="C_Top", k=3, angle=28), 0.03)
    # Behind it its own flat facets once more: where the old mesh has a point on one side of an edge only, the rounded skins part by a hair, and the sun came through.
    flat = old.part(513, mat="C_Top")
    _, corner, N = flat.normals(28)
    n = np.zeros((len(flat.P), 3))
    np.add.at(n, flat.T.ravel(), N[corner.ravel()])
    car.add("Cabin_Dash", smooth_box(flat.like(P=flat.P - unit(n) * 0.0014)), 0.2)
    car.add("Cabin_Dash", take(514, 647, mat="C_Top", shift=2), 0.04)
    car.add("Cabin_Dash", take(549, mat="C_Small", k=3), 0.03)
    car.add("Cabin_Dash", take(535, 536, 635, 636, mat="C_Small"))
    # The strip under it: walnut, and the vents' satin frames with black inside.
    g = pictured(car, old, 331, mat="C_Burl")
    grey = np.ptp(painted("mat_inside_panel", g), axis=1) < 0.12               # the old picture tells the two apart
    frames, wood = parts_by(g, lambda M, N: grey)
    log("frames:", len(frames.T), "wood:", len(wood.T))
    car.add("Cabin_Dash", smooth_box(round_off(wood, 3, 30)), 0.02)
    bright_line("Cabin_Dash", wood, np.linspace(0.158, 0.560, 24), lambda x, z: (x, -0.2, z), (0, 1, 0), 0.14, 0.27)
    inner, front = parts_by(frames, lambda M, N: N[:, 1] > -0.55)
    car.add("Cabin_Dash", smooth_box(round_off(front, 2, 30)).of("C_Satin") + smooth_box(round_off(inner, 2, 30)).of("C_Dark"))
    car.add("Cabin_Dash", take(335, 336, 337, 361, 362, 363, 364, 385, 386, 387, 388, 397, 398, 399, mat="C_Small", k=2, angle=50))
    car.add("Cabin_Dash", take(340, 368, 389, 401, mat="C_Satin", k=2) + take(345, 375, 384, 396, mat="C_Small", k=2))
    # The lower part: almond, its middle black.
    g = old.part(525, mat="C_Low")
    P = g.P[g.T]
    mid = ((P[..., 0] > -0.1345) & (P[..., 0] < 0.1295)).all(1)
    stack, low = parts_by(g, lambda M, N: mid)
    car.add("Cabin_Dash", smooth_box(round_off(low, 3, 30)).shift_uv(0.21, 0.13), 0.03)
    car.add("Cabin_Dash", smooth_box(round_off(stack, 2, 30)).of("C_Gloss"))
    car.add("Cabin_Dash", take(531, 541, mat="C_Small"))
    car.add("Cabin_Dash", keys(280, 281, 283, 284, 285, 287, 290, 291, 292, 294, 295, 297, 301, 302, *range(305, 322), 296))
    screen()
    clock()
    switches()
    small_print()


def on_skin(flat, tree, start_, toward, up=(0, 0, 1)):
    """Lays print onto a mesh: every point of the flat Geo falls along `toward` from its place in the frame that looks down on `start_`."""
    from mathutils import Vector
    f = frame(start_, -np.asarray(toward, float), up)
    P = flat.at(f).P
    out = P.copy()
    for i, p in enumerate(P):
        h, n, _, _ = tree.ray_cast(Vector(p), Vector(toward))
        if h is not None:
            out[i] = np.array(h) + np.array(n) * 0.00008
    return flat.like(P=out)


def small_print():
    """AIRBAG on the passenger's side of the dashboard, as moulded there."""
    from mathutils.bvhtree import BVHTree
    tree = BVHTree.FromPolygons(old.V.tolist(), old.T[old.comp == 513].tolist())
    way = unit(np.array([0, 0.80, -0.60]))
    words = text("AIRBAG", 0.0062, "arial", "C_Legend").split(0.003).tint(0.16)
    car.add("Cabin_Dash", on_skin(words, tree, np.array([0.585, 0.10, 0.42]), way))


def screen():
    S, size = face_of(293, (0, -1, 0))
    log("screen", S[:3, 3].round(4), size.round(4))
    w, h = size[0], size[1]
    d = Picture(car, "screen", w, h, 2048, "#c9c3b2", 0.10)
    X, Y = w / 2, h / 2
    rng = np.random.default_rng(4)
    # A road map by day: fields, a wood, water, roads, the car's own way.
    for _ in range(16):
        c = rng.uniform((-X, -Y), (X, Y))
        k = circle(1.0, 9) * rng.uniform(0.007, 0.018, (9, 1)) * (1.5, 1.0) + c
        d.shape(rounded(np.clip(k, (-X, -Y), (X, Y)), 0.002), str(rng.choice(["#bccaa0", "#b2c492", "#d6d0be", "#c3cdab"])))
    way = lambda pts: spline(np.array(pts, float) * (X, Y), 0.0015)
    d.shape(np.vstack([way([(-1, -0.42), (-0.6, -0.30), (-0.25, -0.62), (0.1, -1.0)]), [(-X, -Y)]]), "#8fb3d0")
    for pts, a, b in (([(-1, 0.55), (-0.4, 0.35), (0.2, 0.62), (1, 0.30)], 0.0016, 0.0011), ([(0.62, -1), (0.50, -0.2), (0.74, 0.3), (0.60, 1)], 0.0016, 0.0011), ([(-0.7, 1), (-0.52, 0.2), (-0.8, -0.1), (-1, -0.12)], 0.0014, 0.0009), ([(0.1, 0.55), (0.52, -0.2), (1, -0.45)], 0.0014, 0.0009)):
        d.line(way(pts), a, "#8d867a").line(way(pts), b, "#fbf8ee")
    main = way([(-0.30, -1), (-0.10, -0.40), (0.02, 0.05), (0.20, 0.35), (0.26, 1)])
    d.line(main, 0.0036, "#a5762c").line(main, 0.0028, "#f3c14f").line(main, 0.0013, "#2f66c8")
    d.shape(moved2(np.array([(0, 0.0052), (0.0040, -0.0042), (0, -0.0020), (-0.0040, -0.0042)]), 0.02 * X, 0.05 * Y, 14), "#c4201a")
    bar, ink = 0.0088, "#e9e9ea"
    d.shape(rect(-X, Y - bar, X, Y), "#17191d").shape(rect(-X, -Y, X, -Y + bar), "#17191d")
    for i, s in enumerate(("Navi", "Audio", "Telefon", "Video", "System")):
        if i == 0:
            d.shape(rect(-X, Y - bar, -X + w / 5, Y), "#6d747e")
        d.words(s, -X + w * (i + 0.5) / 5, Y - bar / 2, 0.0025, ink, "segoeui")
    for i, s in enumerate(("Mode", "Position", "Map", "Target", "50 m")):
        d.words(s, -X + w * (i + 0.5) / 5, -Y + bar / 2, 0.0024, ink, "segoeui")
    d.shape(rect(-X, Y - bar - 0.0100, -X + 0.036, Y - bar), "#22262c").words("B 42", -X + 0.018, Y - bar - 0.0050, 0.0034, ink, "seguisb")
    d.done(lit=0.8)
    car.add("Cabin_Dash", d.face().at(shifted(S, z=0.0003)))
    car.add("Cabin_Dash", take(591, 599, mat="C_Gloss", k=1) + take(367, mat="C_Satin", k=2))


def clock():
    S, size = face_of(303, (0, -1, 0.3))
    log("clock", S[:3, 3].round(4), S[:3, 2].round(3), size.round(4))
    w, h = size[0], size[1]
    d = Picture(car, "clock", w, h, 512, "#c9c8c3", 0.35)
    d.shape(offset(box2(w, h, 0.002), -0.0006), "#dcdbd5").line(offset(box2(w, h, 0.002), -0.0011), 0.00016, "#8a8984", True)
    for i in range(12):
        a = math.radians(30 * i)
        k = min(w / 2 / max(abs(math.sin(a)), 1e-6), h / 2 / max(abs(math.cos(a)), 1e-6)) * 0.86
        long = 0.0024 if i % 3 == 0 else 0.0015
        d.line([(math.sin(a) * k, math.cos(a) * k), (math.sin(a) * (k - long), math.cos(a) * (k - long))], 0.00062 if i % 3 == 0 else 0.00036, "#1b1b1c")
    d.done(lit=0.7)
    car.add("Cabin_Dash", d.face().at(shifted(S, z=0.0004)) + take(378, mat="C_Satin", k=2))
    car.needle("clock_hour", shifted(S, z=0.0006), needle(0.0052, 0.0014, 0.0010, 0.0006, 0.0003, 0.0, 0.0, 0.0004, mat="C_Small"), [[0, 0], [12, 360]])
    car.needle("clock_minute", shifted(S, z=0.0009), needle(0.0078, 0.0016, 0.0007, 0.0004, 0.0003, 0.0009, 0.0006, 0.0006, mat="C_Small", hub_mat="C_Small"), [[0, 0], [60, 360]])


def switches():
    # Light switch: a black plate with a satin ring, the knob with its raised bar, signs round it.
    v = old.V[np.unique(old.T[old.comp == 341])]
    old.used[[341, 359]] = True
    n = np.array([0, -0.94, 0.34])
    L = frame(0.5 * (v.min(0) + v.max(0)) + (0, 0.006, 0), n)
    ring = lathe(bent([(0.0385, -0.012), (0.0385, 0.0022), (0.0372, 0.0036), (0.0350, 0.0024), (0.0345, 0.0006)], 0.0010, 4), 96, mat="C_Satin")
    plate_ = lathe(bent([(0.0347, 0.0010), (0.0215, 0.0016), (0.0, 0.0016)], 0.002, 3), 96, mat="C_Gloss")
    grip = lathe(bent([(0.0205, 0.001), (0.0200, 0.0095), (0.0, 0.0100)], 0.0016, 4), 72, mat="C_Small") + lathe(bent([(0.0212, 0.0012), (0.0212, 0.0034), (0.0203, 0.0040)], 0.0006, 3), 72, mat="C_Satin")
    bar_ = block(0.0100, 0.0370, 0.0110, 0.0035, 0.0022, dish=0.0006, step=0.003, mat="C_Small").move(0, 0, 0.0092) + block(0.0011, 0.0080, 0.0002, 0.0004, 0.0001, mat="C_Legend").move(0, 0.0122, 0.0201)
    signs = [(-62, "park", 0.0042), (-36, None, "0"), (-10, None, "A"), (16, "lamp", 0.0048), (42, "beam", 0.0050), (128, "fog", 0.0048), (-128, "fog", 0.0044)]
    print_ = [(icon(a, b) if a else text(b, 0.0034)).move(0.0282 * math.sin(math.radians(d)), 0.0282 * math.cos(math.radians(d)), 0.0017) for d, a, b in signs]
    back = sheet2(circle(0.0440, 72), mat="C_Dark", z=-0.0085).aged(0, 0)                 # the old switch's opening is a little wider than its ring
    car.add("Cabin_Dash", (Geo.join([ring, plate_, grip.turn(28), bar_.turn(28), *print_]).scale(1.075) + back).at(L))
    v = old.V[np.unique(old.T[old.comp == 359])]
    B = frame(0.5 * (v.min(0) + v.max(0)) + (0, 0.004, 0), n)
    ring = lathe(bent([(0.0262, -0.010), (0.0262, 0.0030), (0.0245, 0.0044), (0.0222, 0.0030), (0.0218, -0.002)], 0.0012, 4), 80, mat="C_Satin")
    cap = lathe(bent([(0.0213, -0.004), (0.0211, 0.0030), (0.0, 0.0026)], 0.0012, 4), 72, mat="C_Small")
    car.add("Cabin_Dash", Geo.join([ring, cap, text("START", 0.0036).move(0, 0.0052, 0.0031), text("ENGINE", 0.0026).move(0, 0.0, 0.0030), text("STOP", 0.0036).move(0, -0.0052, 0.0031)]).at(B))


# --- the instruments ------------------------------------------------------------------------------------------------------------------------------------------------------------
# The faces lean back by TILT degrees and stand 5 mm lower than the old upright ones: the driver looks down on them by ten to fourteen degrees, and along the old level tubes he saw their lips instead
# of the figures at the top.
FACE_Y, FACE_Z, TILT = 0.2952, 0.2774, 10.0
D = frame((-0.3600, FACE_Y, FACE_Z - 0.0050), (0, -1, math.tan(math.radians(TILT))))
IN_ = 0.0180                                                              # the outer dials stand so much nearer to the middle one than the old ones, whose 4, 5 and 1/2 were behind the rim
LEFT, MID, RIGHT = (-0.1422 + IN_, -0.0204), (-0.0024, 0.0), (0.1425 - IN_, -0.0204)
SPEED, REVS, FUEL, WATER = swing(0, 260, -122, 122), swing(0, 6, -120, 120), swing(0, 1, -122, -58), swing(40, 120, 122, 58)


def tube(c, r, x, y):
    """An instrument's tube, cut off slantwise like the old one (part c) and a quarter shorter, square to the leaning face: black inside and outside, on its rounded mouth a fine bright ring.
    r: where it stands on the dial's face; x, y: its middle there."""
    v = old.V[np.unique(old.T[old.comp == c])]
    old.used[c] = True
    m = 0.5 * (v.min(0) + v.max(0))
    a = np.arctan2(v[:, 0] - m[0], v[:, 2] - m[2])
    R = np.hypot(v[:, 0] - m[0], v[:, 2] - m[2]).max()
    bins = [(a >= t) & (a < t + math.radians(12)) for t in np.radians(np.arange(-180, 180, 12))]
    low = np.array([(a[k][v[k, 1].argmin()], v[k, 1].min()) for k in bins if k.sum() > 6])
    c0, c1, c2 = np.linalg.lstsq(np.stack([np.ones(len(low)), np.cos(low[:, 0]), np.sin(low[:, 0])], 1), low[:, 1], rcond=None)[0]
    t = np.linspace(0, 2 * math.pi, 145)[:-1]
    long = 0.75 * (FACE_Y - (c0 + c1 * np.cos(t) + c2 * np.sin(t)))                                       # how far the mouth stands before the face
    W = 0.096 * R
    ring = lambda q, z: np.stack([x + q * np.sin(t), y + q * np.cos(t), np.broadcast_to(z, t.shape)], 1)
    rows = [ring(r, -0.0008), ring(R - W, long - 0.0100), ring(R - 0.92 * W, long - 0.0052), ring(R - 0.72 * W, long - 0.0015), ring(R - 0.58 * W, long - 0.0003), ring(R - 0.45 * W, long),
            ring(R - 0.32 * W, long - 0.0004), ring(R - 0.20 * W, long - 0.0016), ring(R - 0.06 * W, long - 0.0052), ring(R, long - 0.0100), ring(R, FACE_Y - v[:, 1].max())]
    parts = [strip(np.stack(rows[i:j + 1]), True, mat=mat).at(D) for i, j, mat in ((0, 4, "C_Small"), (4, 6, "C_Satin"), (6, 10, "C_Small"))]
    if parts[1].normals()[2].reshape(-1, 3)[:, 1].mean() > 0:
        parts = [g.flip() for g in parts]
    car.add("Cabin_Dash", smooth_box(Geo.join(parts)), 0.03)
    log(f"tube {c}: radius {R:.4f}, inside {R - W:.4f}, mouth {long.min() * 1000:.0f} to {long.max() * 1000:.0f} mm before the face")
    return R - 0.5 * W


def binnacle(tubes):
    """The black face round the tubes: the old one's outline (part 551), its openings where the tubes stand now (each ends within its tube's wall). tubes: (x, y, radius) on the dials' face."""
    PLATE = 0.2632
    t = old.T[old.comp == 551]
    old.used[551] = True
    e = old.V[np.concatenate([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]])][..., [0, 2]] - (D[0, 3], FACE_Z)
    p, w = e[:, 0], e[:, 1] - e[:, 0]
    o = []
    for q in np.linspace(0, 2 * math.pi, 181)[:-1]:                                                         # the farthest edge along every ray from the middle
        d = np.array([math.sin(q), math.cos(q)])
        cross = d[0] * w[:, 1] - d[1] * w[:, 0]
        ok = np.abs(cross) > 1e-9
        far, at = (p[ok, 0] * w[ok, 1] - p[ok, 1] * w[ok, 0]) / cross[ok], (p[ok, 0] * d[1] - p[ok, 1] * d[0]) / cross[ok]
        o.append(d * far[(at > -1e-6) & (at < 1 + 1e-6) & (far > 0)].max())
    o = np.array(o)
    o = evenly(o if area2(o) > 0 else o[::-1], 0.008, True)
    o = offset(o, 0.0010)
    S = frame((D[0, 3], PLATE, FACE_Z), (0, -1, 0))
    holes = []
    for x, y, r in tubes:
        c = into(S, (D @ np.array([x, y, 0, 1.0]))[:3] + D[:3, 2] * ((D[:3, 3] + D[:3, 1] * y)[1] - PLATE) / -D[1, 2])          # where the tube's axis meets the plate
        holes.append(Hole(circle(r, 96, c[0], c[1]) if TILT < 1 else circle(1.0, 96) * (r, r / math.cos(math.radians(TILT))) + c[:2], 0.004, 0.0004))
    car.add("Cabin_Dash", panel(Plane(S), o, holes, 0.0006, 0.006, 0.012, mat="C_Small").shift_uv(0.137, 0.081), 0.03)


def dials():
    INK, RING, BACK, DARK = "#eeeeea", "#dadad6", "#0c0c0d", "#101012"
    d = Picture(car, "dials", 0.420, 0.150, 4096, "#0b0b0c", 0.30)
    font = "arial"
    x, y = MID
    d.disc(x, y, 0.0700, BACK).arc(x, y, 0.0650, 0, 360, 0.0074, RING).arc(x, y, 0.0611, 0, 360, 0.0004, "#77777a")
    d.ticks(x, y, 0.0624, 0.0687, SPEED(np.arange(0, 261, 20)), 0.00150, DARK).ticks(x, y, 0.0634, 0.0687, SPEED(np.arange(10, 260, 20)), 0.00105, DARK).ticks(x, y, 0.0652, 0.0687, SPEED([v for v in range(0, 261, 2) if v % 10]), 0.00036, DARK)
    d.figures(x, y, 0.0534, range(0, 261, 20), SPEED, 0.0068, INK, font, squeeze=0.86)
    d.words("km/h", x, y - 0.0540, 0.0042, INK, font)
    d.disc(x, y, 0.0452, "#0f141b").arc(x, y, 0.0454, 0, 360, 0.0005, "#5e6166").shape(np.vstack([circle(0.0440, 60, x, y, 20, 160)]), "#16202c")
    d.words("+14.5 °C", x, y + 0.0272, 0.0036, "#cfd6de", "segoeui").line([(x - 0.032, y + 0.0205), (x + 0.032, y + 0.0205)], 0.0003, "#6f7c8a").line([(x - 0.032, y - 0.0205), (x + 0.032, y - 0.0205)], 0.0003, "#6f7c8a")
    d.icon("lamp", x - 0.0225, y - 0.0275, 0.0050, "#43a35a")
    x, y = RIGHT
    d.disc(x, y, 0.0510, BACK).arc(x, y, 0.0470, 0, 360, 0.0056, RING).arc(x, y, 0.0440, 0, 360, 0.0004, "#77777a").arc(x, y, 0.0428, REVS(4.8), REVS(6.0), 0.0018, "#c81f17")
    d.ticks(x, y, 0.0449, 0.0498, REVS(np.arange(0, 7)), 0.00130, DARK).ticks(x, y, 0.0458, 0.0498, REVS(np.arange(0.5, 6, 1)), 0.00090, DARK).ticks(x, y, 0.0472, 0.0498, REVS([v / 10 for v in range(61) if v % 5]), 0.00034, DARK)
    d.figures(x, y, 0.0347, range(0, 7), REVS, 0.0072, INK, font, squeeze=0.9)
    d.words("x1000", x, y - 0.0168, 0.0031, INK, font).line([(x - 0.0065, y - 0.0201), (x + 0.0065, y - 0.0201)], 0.0003, INK).words("min", x, y - 0.0234, 0.0031, INK, font)
    x, y = LEFT
    d.disc(x, y, 0.0510, BACK).arc(x, y, 0.0470, 0, 360, 0.0056, RING).arc(x, y, 0.0440, 0, 360, 0.0004, "#77777a")
    d.arc(x, y, 0.0424, FUEL(0), FUEL(1), 0.0020, "#8e8e90").arc(x, y, 0.0424, FUEL(0), FUEL(0.12), 0.0020, "#c81f17").arc(x, y, 0.0424, WATER(120), WATER(40), 0.0020, "#8e8e90").arc(x, y, 0.0424, WATER(120), WATER(112), 0.0020, "#c81f17")
    d.ticks(x, y, 0.0449, 0.0498, [*FUEL(np.array([0, 0.5, 1.0])), *WATER(np.array([40, 80, 120]))], 0.00130, DARK).ticks(x, y, 0.0466, 0.0498, [*FUEL(np.array([0.25, 0.75])), *WATER(np.array([60, 100]))], 0.0008, DARK)
    for v, s in ((0, "0"), (0.5, "1/2"), (1, "1")):
        a = math.radians(FUEL(v))
        d.words(s, x + 0.0335 * math.sin(a), y + 0.0350 * math.cos(a), 0.0052, INK, font)
    d.figures(x, y, 0.0330, (40, 80, 120), WATER, 0.0052, INK, font, squeeze=0.88)
    d.icon("fuel", x - 0.0115, y + 0.0265, 0.0074, INK).icon("temp", x + 0.0115, y + 0.0265, 0.0074, INK)
    d.done(lit=0.9)
    # The faces in their tubes: black walls, a fine bright ring at each mouth.
    tubes = []
    for (x, y), r, c in ((LEFT, 0.0502, 346), (MID, 0.0690, 352), (RIGHT, 0.0502, 358)):
        car.add("Cabin_Dash", d.face(circle(r, 120, x, y)).at(D), 0.02)
        tubes.append((x, y, tube(c, r, x, y)))
    binnacle(tubes)
    hand = needle(0.0440, 0.0110, 0.0021, 0.0010, 0.0009, 0.0068, 0.0040, 0.0030, mat="C_Hand", hub_mat="C_Small")
    second = needle(0.0440, 0.0110, 0.0021, 0.0010, 0.0009, 0.0, 0.0, 0.0018, mat="C_Hand")
    car.needle("speed_kmh", shifted(D, *MID), plate(np.array([(-0.0013, 0.0448), (0.0013, 0.0448), (0.0006, 0.0660), (-0.0006, 0.0660)]), 0.0010, 0.0002, step=0.004, mat="C_Hand").move(z=0.0036).aged(0, 0), table(SPEED, 0, 260))
    car.needle("rpm", shifted(D, *RIGHT), hand, table(REVS, 0, 6))
    car.needle("fuel", shifted(D, *LEFT), hand, table(FUEL, 0, 1))
    car.needle("water", shifted(D, *LEFT), second, table(WATER, 40, 120))
    car.live("lcd", shifted(D, *MID, 0.0004), 0.0660, 0.0330, "white")
    car.sees({"speed": (shifted(D, *MID), 0.066), "revs": (shifted(D, *RIGHT), 0.048), "left": (shifted(D, *LEFT), 0.048), "screen": (face_of(293, (0, -1, 0))[0], 0.040)})


# --- wheel and column -------------------------------------------------------------------------------------------------------------------------------------------------------------
def column():
    g = old.part(421, mat="C_Wheel")
    c, n = np.array([-0.36, 0.04, 0.19]), unit(np.array([0, -0.931, 0.365]))
    for _ in range(8):
        q = g.P - c
        flat = q - (q @ n)[:, None] * n
        rim_ = g.P[np.linalg.norm(flat, axis=1) > 0.172]
        n = np.linalg.svd(rim_ - rim_.mean(0), full_matrices=False)[2][2]
        n = n if n[1] < 0 else -n
        f = frame(c, n)
        q = into(f, rim_)
        c = f[:3, 3] + f[:3, 0] * 0.5 * (q[:, 0].min() + q[:, 0].max()) + f[:3, 1] * 0.5 * (q[:, 1].min() + q[:, 1].max()) + f[:3, 2] * 0.5 * (q[:, 2].min() + q[:, 2].max())
    home = frame(c, n)
    W = home.copy()
    W[:3, 3] += (0, BACK_, UP_)
    here = lambda q: q.like(P=into(home, q.P))
    rim3 = round_off(here(g), 4, 50)
    r = np.hypot(rim3.P[:, 0], rim3.P[:, 1])
    log(f"wheel: middle {c.round(4).tolist()}, axis {n.round(3).tolist()}, radius {r.max():.4f}, at the seat {W[:3, 3].round(4).tolist()}")
    leather = smooth_box(rim3)
    for deg in (12, 168, 60, 120):
        leather = leather.worn((0.182 * math.cos(math.radians(deg)), 0.182 * math.sin(math.radians(deg)), 0.010), 0.050, 0.8)
    parts = [leather]
    pieces = {421: "rim"}
    for numbers, mat, k in (((424,), "C_Top", 4), ((558,), "C_Small", 3), ((351,), "C_Satin", 3), ((354, 355), "C_Chrome", 3), ((559, 560, 562, 563, 571, 572, 573, 574), "C_Small", 1), ((564,), "C_Small", 2)):
        parts.append(smooth_box(here(round_off(old.part(*numbers, mat=mat), k, 38))))
    parts.append(here(keys(261, 262, 264, 265, 266, 267, 270, 271, 272, 274, 275, 277)))
    parts.append(seam(rim3))
    car.steering(W, Geo.join(parts))
    go = lambda q: q.move(0, BACK_, UP_)
    car.add("Cabin_Dash", go(take(566, mat="C_Small", k=3)), 0.03)
    car.add("Cabin_Dash", go(take(544, 568, 556, mat="C_Small", k=3, angle=45) + take(366, mat="C_Satin", k=2)))


def seam(g):
    """The rim's stitches: rays from outside onto the leather, on its inner side a little towards the driver; none on the spokes' sleeves."""
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    tree = BVHTree.FromPolygons(g.P.tolist(), g.T.tolist())
    rho = np.hypot(g.P[:, 0], g.P[:, 1])
    R = 0.5 * (rho.max() + rho[rho > 0.165].min()) if (rho > 0.165).any() else 0.182
    out, run = [], []
    def close():
        if len(run) > 34:
            P, N = np.array([a for a, _ in run[7:-7]]), np.array([b for _, b in run[7:-7]])       # the ends run out in the leather's folds
            for _ in range(3):
                P[1:-1] = 0.5 * P[1:-1] + 0.25 * (P[:-2] + P[2:])
            out.append(thread_along(P, unit(N), 0.0052, 0.0038, 0.0008, 12.0, len(out), 2, "C_Thread", 0.40))
        run.clear()
    lean = math.radians(38)
    for deg in np.arange(-90, 270.5, 0.5):
        a = math.radians(deg)
        e = np.array([math.cos(a), math.sin(a), 0])
        way = -e * math.cos(lean) + np.array([0, 0, math.sin(lean)])
        p, n_, _, far = tree.ray_cast(Vector(e * 0.181 + way * 0.045), Vector(-way), 0.06)
        if p is None or np.hypot(p[0], p[1]) < 0.158 or np.hypot(p[0], p[1]) > 0.180 or n_.dot(Vector(way)) < 0.5:
            close()
            continue
        if run and (np.linalg.norm(np.array(p) - run[-1][0]) > 0.0026 or n_.dot(Vector(run[-1][1])) < 0.93):   # a step in the leather: the seam ends there
            close()
        run.append((np.array(p), np.array(n_)))
    close()
    log(f"rim: {len(out)} runs of stitches")
    return Geo.join(out) if out else Geo(np.zeros((3, 3)), np.array([[0, 1, 2]]))


def pleated(c, inward, spacing=0.100, lean=22.0, deep=0.0030, step=0.022):
    """A door's leather inlay anew, on the old one's place and curve: padded, with sewn pleats that lean forward, and a piping round it that closes the joint to the card."""
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    v = border(old, c)
    old.used[c] = True
    M = frame(v.mean(0), (inward, 0, 0))
    tree = BVHTree.FromPolygons(into(M, old.V).tolist(), old.T[old.comp == c].tolist())
    def base(P):
        out = np.zeros(len(P))
        for i, p in enumerate(P):
            h = tree.ray_cast(Vector((p[0], p[1], 0.2)), Vector((0, 0, -1)))[0]
            out[i] = h[2] if h is not None else tree.find_nearest(Vector((p[0], p[1], 0.0)))[0][2]
        return out
    o = evenly(into(M, v)[:, :2], 0.009, True)
    o = o if area2(o) > 0 else o[::-1]
    way = np.array([inward * math.sin(math.radians(lean)), math.cos(math.radians(lean))])
    across = np.array([way[1], -way[0]])
    seams_, room_ = [], offset(o, -0.010)
    for t in np.arange(-12, 13) * spacing + 0.4 * spacing:
        q = o.mean(0) + across * t + way * np.linspace(-0.5, 0.5, 401)[:, None]
        q = q[inside(q, room_)]
        if len(q) > 12:
            seams_.append(q[[0, -1]])
    skin = FLAT.lifted(pad(o, deep, 0.022), *[groove(q, deep * 0.95, 0.0050) for q in seams_])
    g = panel(skin, o, (), 0.0010, 0.004, step, mat="C_Hide")
    g = g.map(lambda P: P + np.stack([0 * P[:, 0], 0 * P[:, 0], base(P)], 1))
    log(f"inlay {c}: {len(seams_)} seams, {len(g.T)} triangles")
    ring = np.c_[o, base(np.c_[o, 0 * o[:, 0]]) + 0.0002]
    return (g + pipe(ring, 0.0019, 8, up=(0, 0, 1), closed=True, mat="C_Hide")).at(M)


# --- doors ------------------------------------------------------------------------------------------------------------------------------------------------------------------------
def doors():
    for side, s in (("Cabin_Door_L", 1), ("Cabin_Door_R", -1)):
        L = s > 0
        for row, k in (("F", 3), ("R", 2)):
            door = f"mesh_Door{row}{side[-1]}_mat_"
            card = max((c for c in old.find(node=door + "salon_0") if old.low[c][2] < -0.1 and old.high[c][2] < 0.45), key=lambda c: old.area[c])
            w = max(old.find(node=door + "inside_panel_0"), key=lambda c: old.area[c])
            v = old.V[np.unique(old.T[old.comp == w])]
            ys = [y for y in np.linspace(v[:, 1].min(), v[:, 1].max(), 12) if (np.abs(v[:, 1] - y) < 0.05).any()]
            zs = [v[np.abs(v[:, 1] - y) < 0.05, 2].max() - 0.004 for y in ys]
            slope = (zs[3] - zs[0]) / (ys[3] - ys[0]), (zs[-1] - zs[-4]) / (ys[-1] - ys[-4])
            ys, zs = [ys[0] - 0.5, *ys, ys[-1] + 0.5], [zs[0] - 0.5 * slope[0] + 0.004, *zs, zs[-1] + 0.5 * slope[1]]   # the line runs on past the wood's ends
            log("door", side, row, "card", card, "wood", w, "at", np.round(zs, 3).tolist())
            above, below = parts_by(old.part(card, mat="C_Low"), lambda M, N: M[:, 2] > np.interp(M[:, 1], ys, zs))
            car.add(side, smooth_box(round_off(above, k, 32)).of("C_Top").shift_uv(0.05 * card % 1, 0.1), 0.03)
            car.add(side, smooth_box(round_off(below, k, 32)).shift_uv(0.03 * card % 1, 0.2), 0.03)
            car.add(side, take(w, mat="C_Burl", k=k, shift=w % 7), 0.02)
            if row == "F":
                bright_line(side, [w], np.linspace(-0.405, 0.268, 26), lambda y, z, s=s: (-s * 0.55, y, z), (-s, 0, 0), 0.15, 0.33)
                car.add(side, pipe(evenly(border(old, w), 0.012, True) - (0.0016 if L else -0.0016, 0, 0), 0.0019, 8, up=(1, 0, 0), closed=True, mat="C_Dark").aged(0, 0), 0.04)   # the joint round the wood
        node = lambda what, pos: old.find(node=f"mesh_Door{pos}_mat_{what}_0")
        for pos in (("FL", "RL") if L else ("FR", "RR")):
            for c in node("leather", pos):
                car.add(side, pleated(c, 1 if L else -1) if pos[0] == "F" else take(c, mat="C_Hide", k=2), 0.04)
            recess = [c for c in node("inside_panel", pos) if c in (330, 409)]                                          # black behind the lever: bright, it read as cut out of paper
            if recess:
                car.add(side, take(*recess, mat="C_Small", k=2))
            car.add(side, take(*[c for c in node("inside_panel", pos) if not old.used[c]], mat="C_Satin", k=2))
            for c in node("salon", pos):
                if old.used[c]:
                    continue
                low, high, a = old.low[c], old.high[c], old.area[c] * 1e4
                arm = a > 900 and high[2] < 0.10
                car.add(side, take(c, mat="C_Hide" if arm else "C_Small", k=3 if arm else 2, shift=c % 5), 0.03 if a > 900 else 0.015)


def handles():
    """What the old doors lack: the lever in its recess, and the plate with the seat's switches and the memory keys behind it, let into the card."""
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    for side, s, card in (("Cabin_Door_L", -1, 498), ("Cabin_Door_R", 1, 649)):
        H = frame((s * 0.7590, 0.0280, 0.1240), (-s, 0, 0.06))
        way = spline([(-0.038, -0.012, -0.005), (-0.032, -0.002, 0.003), (-0.006, 0.004, 0.0085), (0.030, 0.005, 0.0080), (0.052, 0.005, 0.0)], 0.003)
        way = way * (1 if s < 0 else -1, 1, 1)
        lever = sweep(way, box2(0.0170, 0.0052, 0.0022, 4)[:, ::-1] * (1, -1) if False else box2(0.0170, 0.0052, 0.0022, 4), up=(0, 0, 1), scale=np.interp(np.linspace(0, 1, len(way)), [0, 0.15, 0.6, 1], [0.75, 1.0, 1.05, 0.8]), ends="round", mat="C_Chrome")
        car.add(side, lever.at(H))
        T = old.T[old.comp == card]
        tree = BVHTree.FromPolygons(old.V.tolist(), T.tolist())
        hits = [tree.ray_cast(Vector((s * 0.55, y, z)), Vector((s, 0, 0))) for y in (-0.055, -0.100, -0.145) for z in (0.100, 0.125, 0.150)]
        P = np.array([h[0] for h in hits if h[0] is not None])
        if len(P) < 6:
            log("no card behind the lever", side)
            continue
        n = np.linalg.svd(P - P.mean(0), full_matrices=False)[2][2]
        n = n if n[0] * s < 0 else -n
        K = frame(P[4] if len(P) == 9 else P.mean(0), n)
        rise = max(float(((P - K[:3, 3]) @ n).max()), 0.0) + 0.0008
        w, h = 0.092, 0.066
        o = rounded([(-w / 2 + 0.010, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)], 0.010, True, 8)
        o = o if s < 0 else (o * (-1, 1))[::-1]
        m = lambda x: x if s < 0 else -x
        rim_ = sweep(np.c_[evenly(o, 0.003, True), np.full(len(evenly(o, 0.003, True)), 0.0008)], box2(0.0030, 0.0030, 0.0009, 3), closed=True, mat="C_Satin")
        face = panel(FLAT, offset(o, -0.001), (), 0.0004, 0.006, 0.01, mat="C_Gloss")
        small = [button(0.0145, 0.0085, 0.0014, 0.0012, 0.0005, mat="C_Small", legend=text(t, 0.0034)).geo.move(m(-0.0285 + 0.0170 * i), 0.0225, 0) for i, t in enumerate("123M")]
        back = plate(rounded(np.array([(m(-0.0190), 0.0110), (m(-0.0105), 0.0110), (m(-0.0055), -0.0070), (m(-0.0140), -0.0090)])[:: 1 if s < 0 else -1], 0.0026, True, 5), 0.0070, 0.0014, mat="C_Satin").move(z=0.0066)
        rest = block(0.0110, 0.0068, 0.0066, 0.0024, 0.0014, mat="C_Satin").move(m(-0.0215), 0.0162, 0)
        cushion = block(0.0310, 0.0078, 0.0066, 0.0030, 0.0014, mat="C_Satin").turn(m(4)).move(m(0.0110), -0.0125, 0)
        lock_ = [button(0.0120, 0.0135, 0.0014, 0.0014, 0.0005, mat="C_Small", legend=icon("lock", 0.0060)).geo.move(m(0.0340), y, 0) for y in (0.0010, -0.0150)]
        car.add(side, Geo.join([rim_, face, *small, back, rest, cushion, *lock_]).at(shifted(K, z=rise)), 0.02)


# --- seats, console, floor ---------------------------------------------------------------------------------------------------------------------------------------------------------
def seats():
    car.add("Cabin_Seats", take(419, 432, mat="C_Seat", k=3, angle=50) + take(418, 431, mat="C_Seat", k=2, angle=50, shift=1), 0.03)
    car.add("Cabin_Seats", take(416, 417, mat="C_Seat", k=2, angle=50, shift=2), 0.06)
    car.add("Cabin_Seats", take(422, 435, 423, 427, 434, 420, 433, mat="C_Seat", k=2, angle=50, shift=3), 0.04)
    rest = [c for c in old.find(node="mesh_Body_mat_salon_0", low=(-0.75, -1.9, -0.45), high=(0.75, 0.05, 0.62)) if not old.used[c] and old.high[c][2] < 0.40 and old.area[c] * 1e4 > 25 and c not in (594, 590, 593, 595, 589, 508, 524, 522, 570, 587, 526, 638, 527, 624, 561, 621)]
    log("seats' plastic:", rest)
    car.add("Cabin_Seats", take(*rest, mat="C_Small", k=1), 0.05)
    rods = [c for c in (349, 356, 391, 392) if not old.used[c]]
    car.add("Cabin_Seats", take(*rods, mat="C_Steel", k=2), 0.03)


def sewn(numbers, path, toward=(0, 0, -1), seed=0):
    """Stitches in the leather's own colour on old parts, along a path (3D points over them) that falls onto them along `toward`."""
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    tree = BVHTree.FromPolygons(old.V.tolist(), old.T[np.isin(old.comp, numbers)].tolist())
    runs, last = [[]], None
    for p in evenly(np.array(path, float), 0.002):
        h, n, _, _ = tree.ray_cast(Vector(p), Vector(toward))
        if h is None or n.dot(Vector(toward)) > -0.35 or (last is not None and np.linalg.norm(np.array(h) - last) > 0.005):
            runs.append([])
            last = None
            continue
        last = np.array(h)
        runs[-1].append((last, np.array(n)))
    out = []
    for r in runs:
        if len(r) > 12:
            P, N = np.array([a for a, _ in r]), np.array([b for _, b in r])
            for _ in range(6):
                P[1:-1], N[1:-1] = 0.5 * P[1:-1] + 0.25 * (P[:-2] + P[2:]), 0.5 * N[1:-1] + 0.25 * (N[:-2] + N[2:])
            out.append(thread_along(P + unit(N) * 0.0002, unit(N), 0.0056, 0.0042, 0.0009, 6.0, seed + len(out), 1, "C_Hide", 0.30))
    log(f"stitches on {numbers}: {len(out)} runs, {sum(len(g.T) for g in out)} triangles")
    return Geo.join(out) if out else None


def seams():
    for numbers, x0, x1 in (((426,), -0.093, -0.015), ((429,), 0.015, 0.097)):
        g = sewn(numbers, [(x, y, 0.05) for x, y in rounded([(x0, -0.50), (x0, -0.186), (x1, -0.186), (x1, -0.50)], 0.012, False, 6)])
        if g is not None:
            car.add("Cabin_Console", g)


def middle():
    car.add("Cabin_Console", take(425, 430, mat="C_Low", k=2, shift=4), 0.03)
    car.add("Cabin_Console", take(365, 390, mat="C_Satin", k=2))
    car.add("Cabin_Console", take(589, 590, mat="C_Burl", k=2, shift=2))
    car.add("Cabin_Console", take(593, mat="C_Gloss", k=2))
    car.add("Cabin_Console", keys(286, 298, 304, 288, 289, 299, 300))
    car.add("Cabin_Console", take(595, mat="C_Small", k=2) + take(373, 374, 376, 377, mat="C_Satin", k=3))
    car.add("Cabin_Console", take(428, 426, 429, mat="C_Hide", k=3, angle=45), 0.02)
    car.add("Cabin_Console", take(594, mat="C_Low", k=2), 0.03)
    car.add("Cabin_Console", take(369, 370, 371, 372, 379, 380, 381, 382, 383, mat="C_Small", k=1), 0.03)
    car.add("Cabin_Floor", take(524, mat="C_Carpet", k=2), 0.06)
    car.add("Cabin_Floor", take(522, 570, 587, mat="C_Carpet", k=1, shift=3), 0.05)
    car.add("Cabin_Floor", take(350, 353, 357, 569, 338, 339, mat="C_Rubber", k=2), 0.02)


# --- the roof, the pillars, visors, mirror ---------------------------------------------------------------------------------------------------------------------------------------
def with_room(g, least=0.012):
    """Without the triangles that lie less than `least` under the roof's skin or stand out of it (two dark spots on the roof): there the roof itself stops the sun."""
    skin = [car.shell.ray((x, y, 1.2), (0, 0, -1), "paint", True) if z > 0.55 else None for x, y, z in g.P]
    room = np.array([9.0 if h is None else h[1][2] - z for h, z in zip(skin, g.P[:, 2])])
    log(f"  sheets under the roof: {((room[g.T] < least).any(1)).sum()} of {len(g.T)} triangles left out")
    return pick(g, (room[g.T] >= least).all(1))


def roof():
    cloth, sills = parts_by(old.part(508, mat="C_Lining"), lambda M, N: M[:, 2] > 0.235)
    front, back = parts_by(cloth, lambda M, N: M[:, 1] > -0.80)
    car.add("Cabin_Roof", smooth_box(round_off(front, 3, 30)), 0.04)
    car.add("Cabin_Roof", smooth_box(round_off(back, 2, 30)), 0.08)
    for side in (-1, 1):
        car.add("Cabin_Roof", with_room(outer(parts_by(cloth, lambda M, N: (M[:, 0] * side > 0.46) & (M[:, 1] > -1.10))[0], 900) + outer(old.part(503 if side < 0 else 631), 500)), 0.2)
    car.add("Cabin_Floor", smooth_box(round_off(sills, 2, 30)).of("C_Low"), 0.06)
    car.add("Cabin_Roof", take(503, 631, mat="C_Small", k=2) + take(504, 630, mat="C_Small", k=1) + take(*[c for c in old.find(node="mesh_Body_mat_rubber_0") if old.low[c][1] > -1.75], mat="C_Rubber", k=1), 0.03)
    car.add("Cabin_Roof", take(526, 638, 527, 624, mat="C_Low", k=2, shift=3) + take(529, 565, mat="C_Top", k=2), 0.05)
    car.add("Cabin_Seats", take(561, 621, mat="C_Seat", k=1), 0.05)
    car.add("Cabin_Roof", take(554, 606, mat="C_Lining", k=2, angle=50, shift=4), 0.03)
    car.add("Cabin_Roof", take(592, 596, mat="C_Visor", k=3) + pictured(car, old, 282, mat="C_Lens").aged(0.3, 0.0))
    # The lamp over the rear seats, in its opening in the lining: without it the roof's bare paint showed there.
    car.add("Cabin_Roof", take(*old.find(node="mesh_Body_mat_inside_gauges_0", low=(-0.16, -1.47, 0.68), high=(0.16, -1.34, 0.73)), mat="C_Visor", k=1), 0.02)
    car.add("Cabin_Roof", take(555, 622, 623, mat="C_Visor", k=2), 0.02)
    car.add("Cabin_Roof", take(347, 348, 393, 394, mat="C_Satin", k=1))
    car.add("Cabin_Roof", take(538, 632, mat="C_Small", k=2) + take(342, 343, 400, mat="C_Satin", k=1))
    # The windscreen's black printed border from inside, a millimetre before the old one, which is drawn from outside only: the sky stood in slits round the mirror's foot.
    print_ = old.part(446, mat="C_Small")
    print_ = print_ if (print_.normals()[2].reshape(-1, 3) @ np.array((0, -0.43, -0.90))).mean() > 0 else print_.flip()
    car.add("Cabin_Roof", smooth_box(print_, least=0.35).map(lambda P: P + 0.001 * np.array((0, -0.43, -0.90))), 0.06)
    inner = (0, -0.4, 0.25)
    car.add("Cabin_Roof", lip(border(old, 6)[::2], 0.010, 0.008, 0.0060, inner), 0.03)


def rear_mirror():
    at = np.array([-0.016, -0.078, 0.5430])
    M = frame(at, unit(car.eye - at) + unit((0, -1, 0.03)))
    foot = np.array([0.0, 0.010, 0.6060])
    q = into(M, foot)
    o = rounded([(-0.122, -0.031), (0.122, -0.031), (0.118, 0.035), (-0.118, 0.035)], [0.020, 0.020, 0.016, 0.016], True, 8)
    body, glass = mirror(o, 0.040, 0.0040, 0.0018, [(0.0, 0.006, -0.040), (0.0, 0.018, -0.052), (0.6 * q[0], 0.6 * q[1], 0.6 * q[2] - 0.010), tuple(q)], 0.0085, 0.0130, mat="C_Small")
    car.add("Cabin_Mirror", body.at(M), 0.01)
    # The game takes the mirror's picture from the glass's own origin and leaves out the first 2.7 m; this car's tail ends 2.81 m behind the glass and stood in the picture as a loose piece. The
    # origin lies 14 cm further back, the glass where it belongs.
    f = shifted(M, z=0.0002)
    back = f.copy()
    back[:3, 3] += (0, -0.14, 0)
    single = car._single
    car._single = lambda name, g_, geo, *rest, **more: single(name, back, geo.at(f).at(np.linalg.inv(back)), *rest, **more)
    car.glass(f, glass)
    car._single = single
    old.used[[585, 360, 597, 598]] = True


for part in (dash, dials, column, doors, handles, seats, middle, seams, roof, rear_mirror):
    part()
said(old, 20)
if "slice" in sys.argv:
    car.slice(x=-0.36, name="new_dial", low=(-0.60, -0.1), high=(0.60, 0.72))
    car.slice(x=0.0, name="new_mid", low=(-0.60, -0.15), high=(0.60, 0.72))
car.finish(occlusion=not QUICK, windows=1.0, floor=0.12, to=car.work + "/trial" if "trial" in sys.argv else None)
