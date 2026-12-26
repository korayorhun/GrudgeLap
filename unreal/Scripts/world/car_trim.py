"""The 205's trim made clean (car_headlamps.py, on the lamps' sheet): its paint sheet has two millimetres a texel, so that the red bead in the bumpers and door strips had frayed edges
and filled the whole groove, and the pillars' badges could not be read.

The strips keep the model's shape in black plastic; the groove is filled up to its lips and carries a bead of the real one's width as a body of its own. The badges get a drawn face.
The grille's bars, which ran on into the lamps where nobody could see it, end at them.

And the Testarossa's name on its tail (script())."""
import math
import re

from scipy.spatial import cKDTree

from car_lamps import sampled
from car_plates import Mesh, ndi, np, step, unit

STRIPS = [  # triangles of the part, the bead's width, the middle its cuts turn round (x, z) and where it looks; None: cut across the car
    (3136, 0.0120, (0.35, -1.13), -1.0), (5696, 0.0120, (0.35, 1.66), 1.0), (7904, 0.0100, None, 0.0)]
# colour, metal: the model's chrome (0.65, 0.8) stood white in the sun on deep red, and every stroke that a pixel met or missed showed; at half that contrast the name reads the same from picture to picture.
SCRIPTS = {"flat12": dict(node="^Object_11[34]$", material="^badge$", by=0.0008, rough=0.60, colour=(0.300, 0.306, 0.312), metal=0.45)}
BADGES = {"GTI": (1792, 0.283), "1.9": (1792, 0.330)}                  # by the height of its middle


def rules():
    return [{"material": "^GLP_Paint$", "triangles": n} for n, *_ in STRIPS] + [{"material": "^GLP_Paint$", "triangles": 1792}, {"material": "^uv_2$", "triangles": 16}, {"material": "^uv_2$", "triangles": 5184}]


def cuts(p, uv, t, middle, look, step_=0.004):
    """The strip cut again and again along its way: [(the cut's outward direction, its foot, [(how far out, height, u, v)])]."""
    out = []
    if middle is None:
        stations = np.arange(p[:, 2].min() + 0.001, p[:, 2].max(), step_)
        planes = [(np.array((1.0, 0, 0)), np.array((0.0, 0, z)), np.array((0, 0, 1.0))) for z in stations]
    else:
        foot = np.array((middle[0], 0.0, middle[1]))
        q = p - foot
        a = np.arctan2(q[:, 0], q[:, 2] * look)
        a0 = max(a.min(), math.atan2(-middle[0], np.abs(q[np.abs(p[:, 0]) < 0.02][:, 2]).max()))
        planes = [(d, foot, np.array((math.cos(b), 0, -math.sin(b) * look))) for b in np.arange(a0, a.max(), step_ / 0.42) for d in [np.array((math.sin(b), 0, math.cos(b) * look))]]
    a, w = p[t], uv[t]
    for d, foot, n in planes:
        h = (a - foot) @ n
        cut = (h.min(1) < 0) & (h.max(1) >= 0) & (((a - foot) @ d).max(1) > 0)
        rows = []
        for q, g, e in zip(a[cut], h[cut], w[cut]):
            for i in range(3):
                j = (i + 1) % 3
                if (g[i] < 0) != (g[j] < 0):
                    f = g[i] / (g[i] - g[j])
                    c = q[i] + (q[j] - q[i]) * f
                    rows.append((float((c - foot) @ d), float(c[1]), *(e[i] + (e[j] - e[i]) * f)))
        out.append((d, foot, np.array(rows).reshape(-1, 4)))
    return out


def strips(car, pieces, some, plain, lay, opaque):
    for count, wide, middle, look in STRIPS:
        for s, p, n, uv, t, paint in pieces(car, [{"material": "^GLP_Paint$", "triangles": count}]):
            some(opaque[s], p, n, np.stack([np.mod((p[:, 0] + p[:, 2]) * 4, 1) * 0 + 0.5, np.full(len(p), 0.5)], 1) * 0 + plain("trim", 0.5, 0.5), t)
            runs, run = [], []
            stations = cuts(p, uv, t, middle, look)
            for d, foot, rows in stations:
                place = None
                if len(rows) > 6:
                    c = sampled(car, paint, rows[:, 2:])
                    out = rows[:, 0] > rows[:, 0].max() - 0.045
                    red = (c[:, 0] > 0.55) & (c[:, 1] < 0.35) & out
                    if red.sum() >= 2 and np.ptp(rows[red, 1]) > 0.012:
                        y0, y1 = rows[red, 1].min(), rows[red, 1].max()
                        above, below = out & (rows[:, 1] > y1 - 0.002) & (rows[:, 1] < y1 + 0.022), out & (rows[:, 1] < y0 + 0.002) & (rows[:, 1] > y0 - 0.022)
                        if above.any() and below.any():
                            place = (d, foot, y0, y1, rows[below, 0].max(), rows[above, 0].max())
                if place is None:
                    if len(run) > 4:
                        runs.append(run)
                    run = []
                else:
                    run.append(place)
            if len(run) > 4:
                runs.append(run)
            for run in runs:
                d, foot = np.array([r[0] for r in run]), np.array([r[1] for r in run])
                smooth = lambda v: ndi.gaussian_filter1d(ndi.median_filter(np.array(v), 5, mode="nearest"), 2.0, mode="nearest")
                y0, y1, low, high = (smooth([r[i] for r in run]) for i in (2, 3, 4, 5))
                mid = (y0 + y1) / 2
                # The two halves of a bumper meet in the car's middle: their first cut is carried on to it.
                whole = middle is not None and abs((foot + d * low[:, None])[0, 0]) < 0.02
                reach = lambda q: np.r_[[q[0] + (q[0] - q[3]) * (q[0, 0] / (q[3, 0] - q[0, 0]))], q] if whole else q
                at = lambda y, out: reach(foot + d * ((low + (high - low) * np.clip((y - y0) / (y1 - y0), -0.3, 1.3)) + out)[:, None] + np.c_[np.zeros(len(y)), y, np.zeros(len(y))])
                # The cuts fan out from one middle; the bead looks where its way does.
                way = np.gradient(ndi.gaussian_filter1d(at(mid, 0.0), 1.5, axis=0, mode="nearest"), axis=0)
                d_ = unit(np.c_[way[:, 2], np.zeros(len(way)), -way[:, 0]])
                d_ = d_ * np.sign((d_ * (np.r_[d[:1], d] if whole else d)).sum(1, keepdims=True))
                if whole:
                    d_[0] = (0.0, 0.0, look)
                along = np.r_[0, np.cumsum(np.linalg.norm(np.diff(at(mid, 0.0), axis=0), axis=1))]
                if s > 0:
                    print(f"hothatch: bead {along[-1] * 1000:.0f} mm long in a groove {1000 * np.median(y1 - y0):.0f} mm high")
                flat = lambda y, out, name: (at(y, out), d_, np.tile(plain(name, 0.5, 0.5), (len(d_), 1)))
                for a, b in ((flat(y0 - 0.0015, -0.0022, "trim"), flat(mid - wide / 2, -0.0022, "trim")), (flat(mid + wide / 2, -0.0022, "trim"), flat(y1 + 0.0015, -0.0022, "trim"))):
                    lay(opaque[s], np.stack([a[0], b[0]]), np.stack([a[1], b[1]]), np.stack([a[2], b[2]]), closed=False)
                up = np.array((0.0, 1.0, 0.0))
                rings, normals = [], []
                for q in np.linspace(0, math.pi, 9):
                    y, o = -math.cos(q), math.sin(q) ** 0.6
                    rings.append(at(mid + wide / 2 * y, -0.0022 + 0.0030 * o))
                    normals.append(unit(d_ * max(math.sin(q), 0.15) + up * y * 0.8))
                red = np.tile(plain("red", 0.5, 0.5), (9, len(d_), 1))
                lay(opaque[s], np.stack(rings), np.stack(normals), red, closed=False)
                # Its two ends.
                for i, turn in ((-1, 1.0),) if whole else ((0, -1.0), (-1, 1.0)):
                    end = np.array([r[i] for r in rings])
                    way = unit(np.cross(d_[i], up)) * turn
                    way = way if way @ (at(mid, 0.0)[i] - at(mid, 0.0)[i - turn_index(i)]) > 0 else -way
                    ring = np.r_[end, end.mean(0)[None]]
                    tri = np.array([(k, k + 1, 9) for k in range(8)])
                    good = np.cross(ring[tri[0, 1]] - ring[tri[0, 0]], ring[tri[0, 2]] - ring[tri[0, 0]]) @ way > 0
                    opaque[s].add(ring, np.tile(way, (10, 1)), np.tile(plain("red", 0.5, 0.5), (10, 1)), tri if good else tri[:, ::-1])


def turn_index(i):
    return -1 if i == 0 else 1


def badges(car, pieces, some, plain, opaque, sheet, corner, k, size):
    """corner, k, size: where a badge's picture lies on the sheet and how many pixels it has a millimetre."""
    for s, p, n, uv, t, _ in pieces(car, [{"material": "^GLP_Paint$", "triangles": 1792}]):
        q = p[np.unique(t)]
        name = min(BADGES, key=lambda b: abs(BADGES[b][1] - q[:, 1].mean()))
        z0, z1, y0, y1 = q[:, 2].min(), q[:, 2].max(), q[:, 1].min(), q[:, 1].max()
        # Read from the car's right its front is to the reader's right, from its left to the left.
        u = (z1 - p[:, 2]) if s > 0 else (p[:, 2] - z0)
        x, y = corner[name]
        some(opaque[s], p, n, np.stack([x + 6 + u * 1000 * k, y + 6 + (y1 - p[:, 1]) * 1000 * k], 1) / size, t)
        if s > 0:
            draw_badge(sheet, name, (x, y), k, 1000 * (z1 - z0), 1000 * (y1 - y0))
            print(f"hothatch: badge {name}, {1000 * (z1 - z0):.0f} x {1000 * (y1 - y0):.0f} mm")


LETTERS = {  # strokes in a letter's box, 0 to 1 both ways, y up
    "G": [[(0.96, 0.78), (0.96, 0.97), (0.04, 0.97), (0.04, 0.03), (0.96, 0.03), (0.96, 0.50), (0.52, 0.50)]], "T": [[(0.0, 0.97), (1.0, 0.97)], [(0.5, 0.97), (0.5, 0.0)]], "I": [[(0.5, 1.0), (0.5, 0.0)]],
    "1": [[(0.10, 0.80), (0.60, 0.97), (0.60, 0.0)]], ".": [[(0.5, 0.0), (0.5, 0.02)]], "9": [[(0.96, 0.46), (0.04, 0.46), (0.04, 0.97), (0.96, 0.97), (0.96, 0.03), (0.08, 0.03)]]}
WIDTHS = {"G": 1.0, "T": 0.95, "I": 0.18, "1": 0.40, ".": 0.18, "9": 0.95}


def draw_badge(sheet, name, at, k, wide, tall):
    from PIL import Image, ImageDraw, ImageFilter
    w, h = int(wide * k) + 12, int(tall * k) + 12
    over = 4
    im = Image.new("L", (w * over, h * over), 0)
    d = ImageDraw.Draw(im)
    high = tall * 0.56
    unit_ = high * 1.45                                                # wide letters, as on the real one
    gap = high * 0.34
    total = sum(WIDTHS[c] * unit_ for c in name) + gap * (len(name) - 1)
    x = (wide - total) / 2 - high * 0.09
    thick = high * 0.215
    for c in name:
        for line in LETTERS[c]:
            pts = []
            for a, b in line:
                px = x + thick / 2 + a * max(WIDTHS[c] * unit_ - thick, 0.01)
                py = (tall - high) / 2 + thick / 2 + b * (high - thick)
                pts.append(((6 + (px + py * 0.18) * k) * over, (6 + (tall - py) * k) * over))
            d.line(pts, fill=255, width=int(thick * k * over), joint="curve")
            r = thick * k * over / 2
            for px, py in (pts[0], pts[-1]):
                d.rectangle((px - r, py - r, px + r, py + r), fill=255) if c == "." else d.ellipse((px - r * 0.98, py - r * 0.98, px + r * 0.98, py + r * 0.98), fill=255)
        x += WIDTHS[c] * unit_ + gap
    ink = np.asarray(im.resize((w, h), Image.LANCZOS), np.float32) / 255
    cut = (slice(at[1], at[1] + h), slice(at[0], at[0] + w))
    ground = np.array((0.0135, 0.0135, 0.0140)) * (1 + 0.10 * sheet.fine[cut] + 0.08 * sheet.cloud[cut])[..., None]
    red = np.array((0.43, 0.017, 0.013)) * (1 + 0.04 * sheet.cloud[cut])[..., None]
    sheet.put(at, ground * (1 - ink[..., None]) + red * ink[..., None], 0.55 - 0.12 * ink + 0.03 * sheet.fine[cut], np.zeros((h, w)), 0.35 * ndi.gaussian_filter(ink, 1.5) + 0.012 * sheet.fine[cut], k)


def bars(car, pieces, some, plain, opaque, edge):
    """edge(y): the lamp's inner border at a height."""
    for s, p, n, uv, t, _ in pieces(car, [{"material": "^uv_2$", "triangles": 16}]):
        q = p.copy()
        end = q[:, 0] > 0.41
        q[end, 0] = np.minimum(q[end, 0], edge(q[end, 1]) - 0.0015)
        some(opaque[s], q, n, np.tile(plain("trim", 0.5, 0.5), (len(p), 1)), t)


def locks(car, pieces, some, plain, opaque):
    """The doors' locks were white discs of 45 mm: dark metal, as wide as a lock is."""
    for s, p, n, uv, t, _ in pieces(car, [{"material": "^uv_2$", "triangles": 5184}]):
        q = p[np.unique(t)]
        middle = np.array((0.0, *(q[:, 1:].min(0) + q[:, 1:].max(0)) / 2))
        r = np.hypot(*(p - middle)[:, 1:].T)
        some(opaque[s], middle + (p - middle) * (1, 0.62, 0.62), n, plain("cap", np.clip(r / 0.024, 0, 1) * 0.5, 0.5), t)


def script(key, car, file):
    """A car's name in chrome, its strokes a third wider and duller: from the car behind they are half a pixel wide, and polished they broke up into sparks that came and went. Every outline
    of the letters moves outwards by the same width, the rim round their faces with it."""
    if key not in SCRIPTS:
        return []
    said = SCRIPTS[key]
    own = [i for i, (path, material) in enumerate(car.names) if re.search(said["node"], path.split("/")[-1]) and re.search(said["material"], material)]
    outline = {}
    for i in own:
        # The outlines of this part's front: edges that only one of its faces has.
        t = car.tri[car.node == i]
        n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
        front = np.round(t[n[:, 2] > 0.6 * np.linalg.norm(n, axis=1)][..., :2] * 1e5).astype(np.int64)
        edges = {}
        for a in front:
            for k in range(3):
                p, q, r = tuple(a[k]), tuple(a[(k + 1) % 3]), a[(k + 2) % 3]
                if p != q:
                    edges.setdefault((min(p, q), max(p, q)), []).append(r)
        for (p, q), others in edges.items():
            if len(others) == 1:
                way = np.array((q[1] - p[1], p[0] - q[0]), float)
                way *= -np.sign(way @ (others[0] - np.array(p))) / np.linalg.norm(way)
                outline.setdefault(i, []).append((p, q, way))
    # The face's outline is the rim's inner one, which looks the other way: the part without a rim of its own says where outwards is.
    inner = min(outline, key=lambda i: (car.node == i).sum())
    known = {tuple(sorted((p, q))) for p, q, _ in outline[inner]}
    ways = {}
    for i, rows in outline.items():
        for p, q, way in rows:
            if i == inner or tuple(sorted((p, q))) not in known:
                ways.setdefault(p, []).append(way)
                ways.setdefault(q, []).append(way)
    corners = np.array(list(ways)) * 1e-5
    # Between two edges a corner goes as far as both ask for; at a needle's point no farther than twice the width.
    shift = np.array([np.linalg.lstsq(np.array(w), np.ones(len(w)), rcond=1e-2)[0] for w in ways.values()])
    shift *= np.minimum(1.0, 2.0 / np.maximum(np.linalg.norm(shift, axis=1), 1e-9))[:, None] * said["by"]
    t = car.tri[np.isin(car.node, own)].copy()
    far, at = cKDTree(corners).query(t[..., :2].reshape(-1, 2))
    t[..., :2] += (shift[at] * (far < 0.0006)[:, None]).reshape(-1, 3, 2)
    n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    sound = np.linalg.norm(n, axis=1) > 1e-12
    t, n = t[sound], n[sound]
    look = next(m for m in car.doc["materials"] if re.search(said["material"], m.get("name", "")))
    look = dict(look, name="Script", pbrMetallicRoughness=dict(look["pbrMetallicRoughness"], baseColorFactor=[*said["colour"], 1.0], metallicFactor=said["metal"], roughnessFactor=said["rough"]))
    mesh = Mesh().add(t.reshape(-1, 3), np.repeat(n, 3, 0), np.zeros((3 * len(t), 2)), np.arange(3 * len(t)))
    file.node("Body_Script", file.mesh("Body_Script", [(mesh, file.copied(look))]))
    print(f"{key}: its name in strokes {2000 * said['by']:.1f} mm wider, {len(t)} triangles")
    return [{"node": said["node"], "material": said["material"]}]
