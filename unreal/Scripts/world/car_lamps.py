"""Tail lamps for the cars whose models have none that work behind the chase view: car_outside.py hangs them on the car with the plates.

The level gives every lens of a model its clear glass (GLP_Lens) and lights whatever is called GLP_Brake with the brake and with the lamps, its red parts alone where it has a
picture (build_scene.py, M_BrakeLamp). So the Mercedes stood there with lamps of clear glass and black plastic, the Clio's were black with one red ball, the 205's a painted
panel that never lit, and the Golf's one flat red; those of the Testarossa, the 458, the BRZ and the McLaren were one even red, lit or not, and read as stickers. Here the lamp keeps the
model's own shape, inside and out, and gets a picture drawn for it: ribs, chambers, reflectors, bulbs or diodes, the seams between them and the seal round it, all in the lamp's own plane
(metres outwards along its front, metres up), so that both sides share one. What the picture shows bright burns brighter still when the lamp is lit (BRAKE_LAMP_HLSL), so a bulb is painted no more
than twice as light as the glass round it.

What is painted is ours; the arrangement follows the real cars. M_BrakeLamp reads the picture's colour alone, so relief is painted as light and shade, and red stays pure
(green and blue under 3 % of it): the level lights by that."""
import math
import re

from PIL import Image, ImageDraw

from car_plates import Mesh, ndi, noise, np, read_accessor, step, unit

SIZE = 1024
DUST = np.array((0.27, 0.225, 0.175), np.float32)

# take: the triangles that become the lamp (cars_join.py's rules; both sides); away: what else leaves the model with them; lined: a part that stays and gets a skin in the
# lamp's colours on it as far as the lens reaches (over: the lens). flat: the picture lies in a plane that looks this way (x, z), for a lamp with deep bowls; without it the
# picture follows the front round the car's corner. both: a lamp whose glass has holes in the model takes those faces from the other side's (the Testarossa's right one lacked its whole lowest row,
# the left one that row's outer end). seal, shade: how far the black rim and the shade at the edge reach in (metres), for lamps narrower than a hand.
CARS = {
    "turbohatch": dict(take=[{"node": "GlassTaillight(Amber)?_0$"}], away=[{"node": "^TailLightInner.*_(TaillightRedDeep|TaillightAmber|TaillightInside|RedStripes)_0$"}]),
    "hothatch": dict(take=[{"material": "^GLP_Paint$", "triangles": 6912}]),
    "clio": dict(take=[{"node": "^Object_11$", "box": [[0.50, 0.015, 1.80], [0.86, 0.335, 2.03]]}, {"node": "^Object_11$", "box": [[-0.86, 0.015, 1.80], [-0.50, 0.335, 2.03]]}],
                 away=[{"node": "^Object_56$"}], flat=(0.50, 0.86)),
    "fleet": dict(take=[{"node": "_mat_lights_0$", "box": [[-0.87, 0.040, 2.37], [0.87, 0.258, 2.83]]}], away=[{"node": "_mat_lights_glass2_0$", "box": [[-0.87, 0.040, 2.37], [0.87, 0.258, 2.83]]}],
                  lined={"node": "_mat_plastic_0$", "box": [[-0.88, 0.030, 2.36], [0.88, 0.265, 2.84]]}, over={"node": "_mat_lights_glass_0$", "box": [[-0.88, 0.030, 2.36], [0.88, 0.265, 2.84]]}),
    "flat12": dict(take=[{"node": "^Object_48$", "material": "^GLP_Brake$"}], flat=(0.0, 1.0), both=True, seal=(0.0006, 0.0016), shade=(0.001, 0.010)),
    "458": dict(take=[{"node": "^TailLampFace_[LR]$", "material": "^GLP_Brake$"}], flat=(0.0, 1.0), seal=(0.0004, 0.0012), shade=(0.0005, 0.007)),
    "brz": dict(take=[{"node": "^Object_9$", "material": "^GLP_Brake$"}], seal=(0.0004, 0.0012), shade=(0.0005, 0.007)),
    "v8": dict(take=[{"node": "^Object_104$", "material": "^GLP_Brake$"}], seal=(0.0002, 0.0008), shade=(0.0003, 0.004)),
}


def red(v):
    """A lens's red at a brightness: pure enough for the level to light it."""
    return np.asarray(v, float)[..., None] * np.array((1.0, 0.012, 0.017))


def mixed(a, b, t):
    t = np.asarray(t, float)[..., None]
    return a * (1 - t) + np.asarray(b, float) * t


class Lamp:
    """The right lamp's triangles and its picture's plane. Both lamps are kept (sides), the left one mirrored onto the right."""

    def __init__(self, car, said):
        self.sides, self.pieces, self.said = [], [], said
        for p, n, uv, t, name, look in taken(car, said["take"]):
            right = p[t].mean(1)[:, 0] > 0
            if said.get("both"):
                p, n, uv, t, right = completed(p, n, uv, t, right)
            for s, keep in ((1.0, right), (-1.0, ~right)):
                if keep.any():
                    self.sides.append((s, p, n, t[keep]))
                    if s > 0:
                        self.pieces.append((p, uv, t[keep], name, look))
        lens = [(q, t[q[t].mean(1)[:, 0] > 0]) for q, _, _, t, _, _ in taken(car, [said["over"]])] if "over" in said else []
        p = np.concatenate([q[t].reshape(-1, 3) for q, t in lens or [(q, t) for q, _, t, _, _ in self.pieces]])
        self.flat = unit(np.array(said["flat"], float)) if "flat" in said else None
        # The front bends round the car's corner: its length is measured along the outermost points seen from a middle inside the car.
        self.middle = np.array((p[:, 0].min() - 0.10, p[:, 2].min() - 0.10))
        a, r = self.polar(p)
        cells = np.linspace(a.min() - 1e-6, a.max() + 1e-6, 49)
        i = np.digitize(a, cells) - 1
        far = np.array([r[i == k].max() if (i == k).any() else np.nan for k in range(48)])
        at = (cells[1:] + cells[:-1]) / 2
        far = ndi.gaussian_filter1d(np.interp(at, at[np.isfinite(far)], far[np.isfinite(far)]), 1.0, mode="nearest")
        fine = np.linspace(cells[0], cells[-1], 400)
        line = np.interp(fine, at, far)[:, None] * np.stack([np.cos(fine), np.sin(fine)], 1)
        self.angle, self.run = fine, np.r_[0, np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))]
        s, m = self.along(p), 0.006
        self.s0, self.s1, self.y0, self.y1 = s.min() - m, s.max() + m, p[:, 1].min() - m, p[:, 1].max() + m
        self.Y, self.S = np.mgrid[0:SIZE, 0:SIZE].astype(np.float32) + 0.5
        self.S, self.Y = self.s0 + self.S / SIZE * (self.s1 - self.s0), self.y1 - self.Y / SIZE * (self.y1 - self.y0)
        self.cell = ((self.y1 - self.y0) / SIZE, (self.s1 - self.s0) / SIZE)
        self.shape = self.drawn(lens or [(q, t) for q, _, t, _, _ in self.pieces])
        # Cracks between triangles are none in the lamp.
        self.shape = ndi.binary_closing(np.pad(self.shape, 8), iterations=4)[8:-8, 8:-8]
        holes, count = ndi.label(~self.shape)
        small = np.bincount(holes.ravel(), minlength=count + 1) < SIZE * SIZE * 0.01
        self.shape |= small[holes] & (holes > 0)
        if "lined" in said:
            for p, n, _, t, _, _ in taken(car, [said["lined"]]):
                i = ((self.y1 - p[t][..., 1]) / (self.y1 - self.y0) * SIZE).astype(int)
                k = ((self.along(p) - self.s0) / (self.s1 - self.s0) * SIZE).astype(int)[t]
                inside = ((i >= 0) & (i < SIZE) & (k >= 0) & (k < SIZE)).all(1)
                inside[inside] = self.shape[i[inside], k[inside]].all(1)
                for s in (1.0, -1.0):
                    g = inside & (p[t].mean(1)[:, 0] * s > 0)
                    if g.any():
                        self.sides.append((s, p + n * 0.0012, n, t[g]))
        self.edge = ndi.distance_transform_edt(self.shape, sampling=self.cell).astype(np.float32)
        # The lamp's height at each place along it, by straight lines through its upper and lower outline.
        some = [k for k in range(SIZE) if self.shape[:, k].sum() > SIZE * 0.1]
        some = some[len(some) // 6: -len(some) // 6 or None]
        top, low = (np.polyfit(self.S[0, some], [self.Y[np.flatnonzero(self.shape[:, k])[e], 0] for k in some], 1) for e in (0, -1))
        self.t = (self.Y - np.polyval(low, self.S)) / (np.polyval(top, self.S) - np.polyval(low, self.S))
        self.u = (self.S - self.s0 - m) / (self.s1 - self.s0 - 2 * m)

    def polar(self, p):
        d = np.stack([np.abs(p[:, 0]) - self.middle[0], p[:, 2] - self.middle[1]], 1)
        # From the inner edge (straight behind) outwards, so the angle grows with x.
        return math.pi - np.arctan2(d[:, 1], d[:, 0]), np.hypot(d[:, 0], d[:, 1])

    def along(self, p):
        if self.flat is not None:
            return np.abs(p[:, 0]) * self.flat[1] - p[:, 2] * self.flat[0]
        return np.interp(self.polar(p)[0], self.angle, self.run)

    def drawn(self, pieces, grow=0.0):
        """Where triangles lie in the picture."""
        im = Image.new("L", (SIZE, SIZE), 0)
        d = ImageDraw.Draw(im)
        for p, t in pieces:
            q = np.stack([(self.along(p) - self.s0) / (self.s1 - self.s0) * SIZE, (self.y1 - p[:, 1]) / (self.y1 - self.y0) * SIZE], 1)[t]
            for tri in q:
                d.polygon([tuple(v) for v in tri], fill=1, outline=1)
        m = np.asarray(im, bool)
        return m if not grow else ndi.distance_transform_edt(~m, sampling=self.cell) < grow

    def noise(self, beta, seed, low, high, along=1.0, across=1.0):
        return noise(SIZE, SIZE, beta, 9000 + seed, low, high, along, across).astype(np.float32)

    def finished(self, base):
        """The seal round the lamp, the shade at its edge and the dust of the road along its foot."""
        base = base * (0.45 + 0.55 * step(self.edge, *self.said.get("shade", (0.002, 0.012))))[..., None]
        base = mixed(base, (0.012, 0.012, 0.012), 1 - step(self.edge, *self.said.get("seal", (0.0018, 0.0030))))
        lies = np.clip(0.05 * step(-self.t, -0.35, 0.0) + 0.03 * np.clip(self.noise(1.5, 1, 2, 40), -1, 2), 0, 0.12)
        return np.clip(mixed(base, DUST * 0.6, lies * 0.35), 0, 1)

    def meshes(self):
        out = Mesh()
        for s, p, n, t in self.sides:
            used = np.unique(t)
            back = np.zeros(len(p), np.int64)
            back[used] = np.arange(len(used))
            uv = np.stack([(self.along(p[used]) - self.s0) / (self.s1 - self.s0), (self.y1 - p[used, 1]) / (self.y1 - self.y0)], 1)
            out.add(p[used], n[used], np.clip(uv, 0.001, 0.999), back[t])
        return out


def completed(p, n, uv, t, right):
    """A pair of lamps in one mesh, each with the faces that only the other has, mirrored: a face is missing where no triangle of this side lies over its middle, seen from behind."""
    mirror = np.array((-1.0, 1.0, 1.0))
    a, b = p[t][..., :2], (p * mirror)[t][..., :2]                     # the sides as they stand, and mirrored
    def covered(q, tri):
        x, y, z = tri[:, 0], tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]
        area = y[:, 0] * z[:, 1] - y[:, 1] * z[:, 0]
        ok = np.abs(area) > 1e-9
        d = q[:, None] - x[None, ok]
        u = (d[..., 0] * z[ok, 1] - d[..., 1] * z[ok, 0]) / area[ok]
        v = (y[ok, 0] * d[..., 1] - y[ok, 1] * d[..., 0]) / area[ok]
        return ((u > -1e-3) & (v > -1e-3) & (u + v < 1.001)).any(1)
    points, more, side = [p], [t], [right]
    faces = np.abs(np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]])[:, 2]) > 1e-9       # what looks backwards; the rims' thin faces have no middle to test
    for own in (True, False):
        there = np.flatnonzero((right != own) & faces)
        gone = there[~covered(b[there].mean(1), a[(right == own) & faces])]
        if len(gone):
            print(f"{'right' if own else 'left'} lamp: {len(gone)} faces taken over from the other side")
            points.append(p * mirror)
            more.append(t[gone][:, ::-1] + len(p) * (len(points) - 1))
            side.append(np.full(len(gone), own))
    copies = len(points)
    return (np.concatenate(points), np.concatenate([n] + [n * mirror] * (copies - 1)), np.tile(uv, (copies, 1)), np.concatenate(more), np.concatenate(side))


def taken(car, rules):
    """The body's triangles the rules name, as cars_join.py's drop would take them: (points, normals, texture coordinates, triangles, material's name, material)."""
    for i, m in car.worlds.items():
        node = car.doc["nodes"][i]
        if "mesh" not in node:
            continue
        up, k = [], i
        while k is not None:
            up.append(car.doc["nodes"][k].get("name", ""))
            k = car.parents.get(k)
        if any(re.fullmatch(r"Wheel\d", q) for q in up):
            continue
        for part in car.doc["meshes"][node["mesh"]]["primitives"]:
            look = car.doc["materials"][part["material"]] if "material" in part else {}
            fit = [r for r in rules if ("node" not in r or any(re.search(r["node"], q) for q in up)) and ("material" not in r or re.search(r["material"], look.get("name", "")))]
            if not fit:
                continue
            p = read_accessor(car.doc, car.blob, part["attributes"]["POSITION"]).astype(float) @ m[:3, :3].T + m[:3, 3]
            t = read_accessor(car.doc, car.blob, part["indices"]).astype(np.int64).ravel() if "indices" in part else np.arange(len(p))
            t = t[: len(t) // 3 * 3].reshape(-1, 3)
            hit = np.zeros(len(t), bool)
            for r in fit:
                if r.get("triangles", len(t)) == len(t):
                    low, high = np.array(r["box"], float) if "box" in r else (np.full(3, -9.0), np.full(3, 9.0))
                    hit |= ((p[t].mean(1) >= low) & (p[t].mean(1) <= high)).all(1)
            if not hit.any():
                continue
            n = read_accessor(car.doc, car.blob, part["attributes"]["NORMAL"]).astype(float) @ np.linalg.inv(m[:3, :3])
            uv = read_accessor(car.doc, car.blob, part["attributes"]["TEXCOORD_0"]).astype(float) if "TEXCOORD_0" in part["attributes"] else np.zeros((len(p), 2))
            yield p, unit(n), uv, t[hit][:, ::-1] if np.linalg.det(m[:3, :3]) < 0 else t[hit], node.get("name", ""), look


# --- the four pictures ----------------------------------------------------------------------------------------------------------------------------------------------------
def ribs(x, pitch, sharp=0.75):
    """Prisms seen from the front: each lit on one flank and dark in its groove, from -1 to 1."""
    f = np.mod(x / pitch, 1.0)
    return np.where(f < sharp, f / sharp, (1 - f) / (1 - sharp)) * 2 - 1


def bulb(lamp, u, t, wide, tall):
    return np.exp(-((lamp.u - u) / wide) ** 2 - ((lamp.t - t) / tall) ** 2)


def seam(d, half=0.0011, soft=0.0008):
    """1 on a line whose distance is d (metres)."""
    return 1 - step(np.abs(d), half, half + soft)


def turbohatch(lamp):
    """Red above and below, a smoked band between them in two halves, three chambers in the lower red."""
    S, Y, u, t = lamp.S, lamp.Y, lamp.u, lamp.t
    tall = lamp.y1 - lamp.y0
    fine, cloud = lamp.noise(0.6, 11, 40, 500), lamp.noise(1.3, 12, 2, 30)
    line = ribs(Y, 0.0032)
    bright = 0.30 + 0.16 * bulb(lamp, 0.62, 0.86, 0.30, 0.10) + 0.05 * bulb(lamp, 0.15, 0.86, 0.10, 0.12)
    lower = 0.235 + 0.25 * bulb(lamp, 0.50, 0.24, 0.17, 0.17) + 0.018 * cloud
    # The outer chamber is a bare reflector (prisms both ways), the inner one lies deeper.
    outer, inner = step(u, 0.715, 0.720), 1 - step(u, 0.265, 0.270)
    cube = ribs(S + Y * 0.5, 0.0062, 0.5) * ribs(S - Y * 0.5, 0.0062, 0.5)
    lower = lower * (1 - outer) + (0.27 + 0.075 * cube + 0.012 * cloud) * outer
    lower = lower * (1 - inner) + (0.165 + 0.05 * ribs(S, 0.0045) + 0.06 * bulb(lamp, 0.12, 0.22, 0.08, 0.14)) * inner
    value = np.where(t > 0.5, bright, lower) * (1 + 0.17 * line * np.where(t > 0.5, 1.0, 1 - 0.8 * outer)) * (1 + 0.03 * fine)
    base = red(value)
    # The smoked band: the indicator's amber shines through its upper half, the lower is nearly black.
    smoke = np.array((0.062, 0.049, 0.043)) * (1 + 0.22 * line + 0.10 * cloud)[..., None] + np.array((0.115, 0.046, 0.006)) * (bulb(lamp, 0.42, 0.675, 0.24, 0.07) * (1 + 0.25 * line))[..., None]
    deep = np.array((0.036, 0.019, 0.018)) * (1 + 0.20 * line)[..., None] + np.array((0.050, 0.010, 0.006)) * bulb(lamp, 0.55, 0.53, 0.25, 0.06)[..., None]
    base = mixed(base, 0, 0)
    band = step(t, 0.462, 0.466) * (1 - step(t, 0.742, 0.746))
    base = base * (1 - band[..., None]) + np.where((t > 0.60)[..., None], smoke, deep) * band[..., None]
    lines = np.maximum.reduce([seam((t - 0.744) * tall), seam((t - 0.600) * tall, 0.0007), seam((t - 0.464) * tall)])
    walls = np.maximum(seam((u - 0.7175) * (lamp.s1 - lamp.s0), 0.0006, 0.0014), seam((u - 0.2675) * (lamp.s1 - lamp.s0), 0.0006, 0.0014)) * (t < 0.464)
    return mixed(base, (0.020, 0.009, 0.009), np.maximum(lines, walls * 0.75))


def hothatch(lamp):
    """A red L with coarse ribs across it, smoked glass over indicator and reversing lamp in its elbow."""
    S, Y, u, t = lamp.S, lamp.Y, lamp.u, lamp.t
    fine, cloud = lamp.noise(0.6, 21, 40, 500), lamp.noise(1.3, 22, 2, 30)
    line, prisms = ribs(Y, 0.0052, 0.7), ribs(S, 0.0036, 0.5)
    value = 0.27 + 0.17 * bulb(lamp, 0.30, 0.74, 0.22, 0.20) + 0.11 * bulb(lamp, 0.80, 0.80, 0.16, 0.16) + 0.07 * bulb(lamp, 0.17, 0.25, 0.12, 0.22) + 0.012 * cloud
    base = red(value * (1 + 0.30 * line + 0.06 * prisms + 0.03 * fine))
    # The elbow is where the model's own picture has its amber: metres inwards from its outline (negative outside).
    amber = []
    for p, uv, t_, _, look in lamp.pieces:
        colour = lamp.sampled(look, uv[t_].mean(1))
        amber.append((p, t_[colour[:, 1] > 0.4 * colour[:, 0]]))
    m = ndi.binary_closing(np.pad(lamp.drawn(amber), 8, mode="edge"), iterations=5)[8:-8, 8:-8]
    # Beyond the lens the region goes on, so that its outer edge is the lens's own.
    m |= ~lamp.shape & (ndi.distance_transform_edt(~m) < ndi.distance_transform_edt(~(lamp.shape & ~m)))
    inside = ndi.gaussian_filter(ndi.distance_transform_edt(m, sampling=lamp.cell) - ndi.distance_transform_edt(~m, sampling=lamp.cell), 5)
    glass = np.array((0.150, 0.118, 0.098)) * (1 + 0.34 * line + 0.10 * prisms + 0.08 * cloud)[..., None]
    glass = glass + np.array((0.26, 0.105, 0.030)) * (bulb(lamp, 0.80, 0.24, 0.13, 0.17) * (1 + 0.3 * line))[..., None] + np.array((0.20, 0.19, 0.18)) * (bulb(lamp, 0.54, 0.22, 0.07, 0.16) * (1 + 0.3 * line))[..., None]
    base = mixed(base, glass, step(inside, 0.0, 0.0006))
    base = mixed(base, (0.030, 0.012, 0.011), seam(inside, 0.0009, 0.0008))
    return mixed(base, (0.34, 0.25, 0.22), seam(inside - 0.0024, 0.0003, 0.0006) * 0.5)


def clio(lamp):
    """Red all over with bowls and chambers in the model's own depth; the big bowl is the clear one."""
    S, Y, u, t = lamp.S, lamp.Y, lamp.u, lamp.t
    fine, cloud = lamp.noise(0.6, 31, 40, 500), lamp.noise(1.3, 32, 2, 30)
    # The model's bowl: its middle and rim as they lie in the picture.
    inside, s, y = lamp.bowl
    d, a = np.hypot(S - s, Y - y), np.arctan2(Y - y, S - s)
    R = float(inside.max())
    value = 0.30 + 0.07 * ribs(Y, 0.0040) + 0.015 * cloud + 0.02 * fine
    lower = 1 - step(t, 0.27, 0.30)
    value = value + lower * (0.07 * ribs(S, 0.0065, 0.5) + 0.08 * bulb(lamp, 0.35, 0.12, 0.20, 0.10))
    base = red(np.clip(value + 0.13 * bulb(lamp, 0.62, 0.80, 0.14, 0.08), 0.05, 1))
    # The clear one: a reflector of upright facets behind plain glass with a few fine lines across.
    facet = np.floor((S - s) / 0.0105)
    shine = 0.44 + 0.30 * np.abs(np.sin(facet * 2.1 + 0.6)) * (0.6 + 0.4 * np.cos((Y - y) / R * 1.9 + facet)) + 0.10 * ribs(S - s, 0.0105, 0.5)
    shine = shine * (0.45 + 0.55 * step(inside, 0.002, 0.040)) * (1 - 0.5 * np.exp(-(d / 0.016) ** 2)) * (1 - 0.25 * seam(np.mod(Y - y + 0.011, 0.022) - 0.011, 0.0005, 0.0007))
    silver = shine[..., None] * np.array((1.0, 0.985, 0.965)) + np.array((0.24, 0.085, 0.004)) * np.exp(-(d / 0.0125) ** 2)[..., None] * (0.7 + 0.3 * np.cos(a * 6))[..., None]
    base = mixed(base, silver, step(inside, -0.0008, 0.0008))
    return mixed(base, (0.060, 0.004, 0.005), seam(inside + 0.0010, 0.0010, 0.0010) * 0.85)


def fleet(lamp):
    """Light guides and diodes in a dark red housing, a clear band along the foot."""
    S, Y, t = lamp.S, lamp.Y, lamp.t
    fine, cloud = lamp.noise(0.6, 41, 40, 500), lamp.noise(1.3, 42, 2, 30)
    groups = {"white": [], "guide": [], "bead": [], "grey": []}
    for p, uv, t_, name, look in lamp.pieces:
        if "lights" not in name:
            continue
        colour = lamp.sampled(look, uv[t_].mean(1))
        kind = np.where(colour.min(1) > 0.8, "white", np.where(colour[:, 1] > 0.10, "grey", np.where(colour[:, 0] > 0.39, "bead", "guide")))
        for k in groups:
            if (kind == k).any():
                groups[k].append((p, t_[kind == k]))
    white, guide, bead, grey = (lamp.drawn(groups[k]) if groups[k] else np.zeros_like(lamp.shape) for k in ("white", "guide", "bead", "grey"))
    near = lambda m, far: np.exp(-(ndi.distance_transform_edt(~m, sampling=lamp.cell) / far) ** 1.3)
    # The housing takes the guides' colour next to them; upright ribs stand between them.
    base = red(np.clip(0.060 + 0.16 * near(guide, 0.007) + 0.10 * near(bead, 0.008) + 0.018 * ribs(S, 0.0085, 0.5) + 0.010 * cloud, 0.01, 1))
    base = np.where(grey[..., None], np.array((0.115, 0.100, 0.100)) * (1 + 0.1 * cloud)[..., None], base)
    # The outer end is the side's reflector, darker than the guides.
    base = np.where(guide[..., None], red((0.50 + 0.10 * ribs(S, 0.0030, 0.5) + 0.03 * fine) * (1 - 0.55 * step(lamp.u, 0.80, 0.84))), base)
    base = np.where(bead[..., None], red(0.62 + 0.05 * fine), base)
    # The clear band: cushions 22 mm wide, each brighter towards its middle.
    f = np.mod(S / 0.022, 1.0) - 0.5
    clear = 0.60 + 0.20 * np.cos(f * math.pi * 2) - 0.22 * (np.abs(f) > 0.46) + 0.10 * ribs(Y, 0.0042, 0.5) + 0.04 * cloud
    return np.where(white[..., None], clear[..., None] * np.array((0.98, 1.0, 1.0)), base)


def flat12(lamp):
    """Plain red glass with upright flutes, two bulbs side by side behind it, a wall between their chambers."""
    S, Y, u = lamp.S, lamp.Y, lamp.u
    fine, cloud = lamp.noise(0.6, 51, 40, 500), lamp.noise(1.3, 52, 2, 30)
    value = 0.330 + 0.36 * bulb(lamp, 0.255, 0.56, 0.13, 0.34) + 0.36 * bulb(lamp, 0.745, 0.56, 0.13, 0.34) + 0.018 * cloud
    value = value * (1 + 0.17 * ribs(S, 0.0080, 0.5) + 0.08 * ribs(Y, 0.0034) + 0.03 * fine)
    return mixed(red(value), (0.020, 0.009, 0.009), seam((u - 0.5) * (lamp.s1 - lamp.s0), 0.0008, 0.0018) * 0.7)


def ring458(lamp):
    """A ring of dark red glass cut into 32 sectors, a diode under the dome that the model has in each, their light run together into a pale circle."""
    s, y = (lamp.s0 + lamp.s1) / 2, (lamp.y0 + lamp.y1) / 2
    d, f = np.hypot(lamp.S - s, lamp.Y - y), np.mod(np.arctan2(lamp.S - s, lamp.Y - y) / (2 * math.pi / 32), 1.0) - 0.5
    across, along = d - 0.0625, f * 2 * math.pi / 32 * 0.0625
    value = 0.165 + 0.055 * ribs(f + 0.5, 1.0, 0.5) + 0.16 * np.exp(-(across / 0.0085) ** 2) + 0.42 * np.exp(-(np.hypot(across, along) / 0.0036) ** 2) + 0.010 * lamp.noise(1.3, 62, 2, 30)
    return mixed(red(value), (0.020, 0.006, 0.006), seam((np.abs(f) - 0.5) * 2 * math.pi / 32 * d, 0.0002, 0.0006) * 0.5)


def brz(lamp):
    """A tube of light that follows the lens's outline a finger's breadth inside it, dark red glass with level ribs round it."""
    value = 0.150 + 0.035 * ribs(lamp.Y, 0.0050) + 0.015 * lamp.noise(1.3, 72, 2, 30) + 0.12 * np.exp(-((lamp.edge - 0.0095) / 0.0075) ** 2)
    return red(value + 0.36 * np.exp(-((lamp.edge - 0.0095) / 0.0030) ** 2) * (1 + 0.10 * ribs(lamp.S, 0.0120, 0.5)))


def v8(lamp):
    """A bar of light: pale along its middle, a diode every twelve millimetres just to be made out."""
    half = float(np.percentile(lamp.edge[lamp.shape], 97))
    core = step(lamp.edge, 0.25 * half, 0.95 * half)
    return red(0.150 + (0.38 + 0.09 * ribs(lamp.S, 0.0120, 0.5)) * core + 0.010 * lamp.noise(1.3, 82, 2, 30))


def build(key, car, file):
    """The lamps as a mesh with its material in the file, and the rules that take the old ones away; None for a car that keeps its own."""
    if key not in CARS:
        return None
    said = CARS[key]
    lamp = Lamp(car, said)
    lamp.sampled = lambda look, uv: sampled(car, look, uv)
    if key == "clio":
        lamp.bowl = bowl(lamp)
    base = lamp.finished({"turbohatch": turbohatch, "hothatch": hothatch, "clio": clio, "fleet": fleet, "flat12": flat12, "458": ring458, "brz": brz, "v8": v8}[key](lamp))
    file.doc["materials"].append({"name": "GLP_Brake", "pbrMetallicRoughness": {"baseColorTexture": file.image(base, True), "metallicFactor": 0.0, "roughnessFactor": 0.15}})
    print(f"{key}: tail lamps, {1000 * (lamp.s1 - lamp.s0):.0f} mm along their front by {1000 * (lamp.y1 - lamp.y0):.0f} mm, {sum(len(t) for _, _, _, t in lamp.sides)} triangles")
    return lamp.meshes(), len(file.doc["materials"]) - 1, said["take"] + said.get("away", [])


def sampled(car, look, uv):
    """The model's own picture at texture coordinates."""
    import io
    ref = look["pbrMetallicRoughness"]["baseColorTexture"]["index"]
    im = car.doc["images"][car.doc["textures"][ref]["source"]]
    v = car.doc["bufferViews"][im["bufferView"]]
    a = np.asarray(Image.open(io.BytesIO(bytes(car.blob[v.get("byteOffset", 0): v.get("byteOffset", 0) + v["byteLength"]]))).convert("RGB"), float) / 255
    h, w = a.shape[:2]
    return a[(np.mod(uv[:, 1], 1) * (h - 1)).astype(int), (np.mod(uv[:, 0], 1) * (w - 1)).astype(int)]


def bowl(lamp, deep=0.004):
    """The Clio's big bowl in the picture: metres inwards from its rim (negative outside) and its middle (s, y). It is the deepest hollow behind the housing's smooth front."""
    im = Image.new("F", (SIZE, SIZE), -9.0)
    d = ImageDraw.Draw(im)
    rows = []
    for p, _, t, _, _ in lamp.pieces:
        r = p[:, 0] * lamp.flat[0] + p[:, 2] * lamp.flat[1]
        q = np.stack([(lamp.along(p) - lamp.s0) / (lamp.s1 - lamp.s0) * SIZE, (lamp.y1 - p[:, 1]) / (lamp.y1 - lamp.y0) * SIZE], 1)
        rows += [(float(r[k].mean()), [tuple(v) for v in q[k]]) for k in t]
    for r, tri in sorted(rows, key=lambda r: r[0]):
        d.polygon(tri, fill=r, outline=r)
    r = np.asarray(im)
    seen = r > -5
    x, y = (lamp.S - lamp.s0) / (lamp.s1 - lamp.s0) * 2 - 1, (lamp.Y - lamp.y0) / (lamp.y1 - lamp.y0) * 2 - 1
    terms = np.stack([x ** i * y ** j for i in range(5) for j in range(5 - i)], -1)
    front = seen.copy()
    for _ in range(30):
        k, *_ = np.linalg.lstsq(terms[front][::23], r[front][::23], rcond=None)
        front = seen & (r > terms @ k - 0.003)
    behind = np.where(seen, terms @ k - r, 0)
    label, count = ndi.label(ndi.binary_opening(behind > deep, iterations=6))
    m = ndi.binary_fill_holes(label == 1 + int(np.argmax(ndi.maximum(behind, label, range(1, count + 1)))))
    e = lambda q: ndi.distance_transform_edt(q, sampling=lamp.cell)
    inside = ndi.gaussian_filter(e(m) - e(~m), 4).astype(np.float32)
    print(f"clio: the clear bowl is {2000 * inside.max():.0f} mm wide")
    return inside, float(lamp.S[m].mean()), float(lamp.Y[m].mean())
