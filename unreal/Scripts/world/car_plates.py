"""Number plates for the cars: python car_plates.py [key ...] [to=<folder>] writes Import/Cars/outside/<key>.glb and <key>.json, which cars_join.py hangs on the car's body
(more parts for the outside come from car_outside.py, which calls this one).

The design is the world's own: no state, country or maker stands behind it. A plate is pressed aluminium under reflecting sheeting: the characters and the border stand
1.3 mm proud (normal map), only their tops took the ink, the ink is chipped along the edges, rain has left dust at the lower edge and two runs of rust under the
screws. Two sizes, whichever fits the car's own recess: 305 x 152 mm and 520 x 110 mm. Each lies in a thin black frame whose skirt reaches back to the bodywork,
because bumpers are curved and plates are not.

Where a plate goes is measured on the car: the outermost skin over the plate's rectangle, seen straight on, gives its tilt, and it stands on the highest place."""
import io
import json
import math
import os
import site
import sys

sys.path.append(site.getusersitepackages())
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage as ndi

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from prepare_car_model import load, save, world_matrices  # noqa: E402
from prepare_model_car import read_accessor  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
MODELS = os.path.join(ROOT, "game", "assets", "models")
OUT = os.path.join(ROOT, "unreal", "Import", "Cars", "outside")
FONT = os.path.join(ROOT, "unreal", "Import", "World", "Steel", "_src", "font", "Overpass[wght].ttf")   # SIL Open Font License (steel_fetch.py)

# Sizes in millimetres: width, height, corner radius, height of the characters, the widest the line of characters may be, texels a millimetre, the sheet's size.
KINDS = {
    "us": dict(w=305.0, h=152.0, r=15.0, cap=70.0, wide=262.0, k=6.4, sheet=(2048, 1024), inset=5.5, bead=3.0),
    "eu": dict(w=520.0, h=110.0, r=11.0, cap=74.0, wide=404.0, k=3.8, sheet=(2048, 512), inset=3.6, bead=2.6),
}
# Reflecting sheeting is beads behind a film: by day clearly darker than white paper or a painted line. As bright as paper it burned out in the sun and its letters went with it.
CREAM, WHITE = (0.50, 0.475, 0.385), (0.50, 0.50, 0.48)
UPRIGHT = 0.165            # an upright stroke's width as a share of the characters' height, after the line was pressed to its room
FILM = 0.1                 # how strongly that film mirrors, as the engine's Specular: the signs' share of a plastic's 0.5
BLUE, BLACK = (0.0105, 0.0235, 0.105), (0.0125, 0.0125, 0.0135)

# at: the plate's middle in the car's frame (metres, x right, y up); size: a plate cut a little smaller where the recess is; lean: degrees (its foot further out: minus),
# where the skin under it is no guide; hung: below the bumper; drop: the old model's own plate.
CARS = {
    "flat12": dict(kind="eu", text="GRUDGE", ground=CREAM, ink=BLUE, rear=dict(at=(0.0, -0.1715), size=0.975)),
    "v8": dict(kind="us", text="LOOP 33", ground=CREAM, ink=BLUE, rear=dict(at=(0.0, -0.150))),
    "brz": dict(kind="us", text="BOXER 4", ground=WHITE, ink=BLUE, rear=dict(at=(0.0, 0.104))),
    "hothatch": dict(kind="eu", text="89 STUNT", ground=WHITE, ink=BLACK, rear=dict(at=(0.0, -0.2035), size=0.94, lean=4.0), front=dict(at=(0.0, -0.268), size=0.94, lean=6.0)),
    "five": dict(kind="eu", text="GRAVEL", ground=WHITE, ink=BLACK, rear=dict(at=(0.0, 0.130)), front=dict(at=(0.0, -0.178)), drop=[{"material": "^Number$"}]),
    "turbohatch": dict(kind="eu", text="BIG AIR", ground=WHITE, ink=BLACK, rear=dict(at=(0.0, -0.146)), front=dict(at=(0.0, -0.182)), drop=[{"node": "^License"}]),
    "estate": dict(kind="eu", text="SUNDAY", ground=CREAM, ink=BLACK, rear=dict(at=(-0.073, -0.083), size=0.96, over=(-0.115, -0.045)), front=dict(at=(0.0, -0.296), hung=True)),
    "saloon": dict(kind="eu", text="UNCLE 76", ground=CREAM, ink=BLACK, rear=dict(at=(-0.004, 0.022), size=0.94), front=dict(at=(-0.008, -0.2075), size=0.94, lean=0.0, over=(-0.245, -0.170)), drop=[{"material": "^Chrome$", "box": [[-0.26, -0.28, -1.775], [0.25, -0.13, -1.755]]}]),
    "fleet": dict(kind="eu", text="NIGHT 8", ground=WHITE, ink=BLUE, rear=dict(at=(0.0, 0.120)), front=dict(at=(0.0, -0.270))),
    "458": dict(kind="eu", text="9000 RPM", ground=WHITE, ink=BLUE, rear=dict(at=(0.0, -0.088)), front=dict(at=(0.0, -0.182)), drop=[{"node": "^NumberPlate"}]),
    "clio": dict(kind="eu", text="HOT LAP", ground=WHITE, ink=BLACK, rear=dict(at=(0.012, 0.110)), front=dict(at=(0.012, -0.222), lean=5.0), drop=[{"material": "^Plaque$"}]),
}


# --- the picture of a plate -------------------------------------------------------------------------------------------------------------------------------------------------
def noise(h, w, beta, seed, low, high, along=1.0, across=1.0):
    """A random field of mean 0 and deviation 1: spectrum k^-beta between low and high cycles a metre at 1000 texels a metre, stretched by along and across."""
    r = np.random.default_rng(seed)
    f = np.hypot(np.fft.rfftfreq(w)[None] * 1000.0 * along, np.fft.fftfreq(h)[:, None] * 1000.0 * across)
    s = np.where((f >= low) & (f <= high), 1.0 / np.maximum(f, 1e-6) ** beta, 0.0)
    n = np.fft.irfft2((r.standard_normal(s.shape) + 1j * r.standard_normal(s.shape)) * s, (h, w))
    return (n - n.mean()) / max(n.std(), 1e-9)


def step(a, low, high):
    t = np.clip((a - low) / (high - low), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


class Face:
    """A plate in millimetres, origin in its middle, y up, drawn three times as fine as the sheet."""
    FINE = 3

    def __init__(self, kind):
        self.d = KINDS[kind]
        self.W, self.H = self.d["sheet"]
        self.k = self.d["k"]

    def spot(self, x, y):
        return (x + self.d["w"] / 2) * self.k * self.FINE, (self.d["h"] / 2 - y) * self.k * self.FINE

    def mask(self, draw):
        im = Image.new("L", (self.W * self.FINE, self.H * self.FINE), 0)
        draw(im, ImageDraw.Draw(im))
        return np.asarray(im.resize((self.W, self.H), Image.LANCZOS), np.float32) / 255.0

    def border(self, inset, width, radius):
        def draw(im, d):
            for i, fill in ((inset, 255), (inset + width, 0)):
                a, b = self.spot(-self.d["w"] / 2 + i, self.d["h"] / 2 - i), self.spot(self.d["w"] / 2 - i, -self.d["h"] / 2 + i)
                d.rounded_rectangle((*a, *b), max(radius - i, 1.0) * self.k * self.FINE, fill=fill)
        return self.mask(draw)

    def text(self, line, cap, x, y, weight=700, track=0.06, wide=None):
        """A line of capitals of a given height round (x, y), pressed together when it would be wider than wide."""
        font = ImageFont.truetype(FONT, 600)
        font.set_variation_by_axes([weight])
        box = font.getbbox("H")
        tall = box[3] - box[1]
        steps = [font.getlength(c) + track * tall if c != " " else 0.42 * tall for c in line]
        strip = Image.new("L", (int(sum(steps)) + 200, 900), 0)
        d, at = ImageDraw.Draw(strip), 100.0
        for c, s in zip(line, steps):
            d.text((at, 150 - box[1]), c, font=font, fill=255)
            at += s
        ink = strip.getbbox()
        strip = strip.crop((ink[0], 120, ink[2], 180 + tall))
        f = cap / tall * self.k * self.FINE
        w = strip.width * f
        if wide and w > wide * self.k * self.FINE:
            # Pressed together, a line loses its upright strokes first (8 mm beside lying ones of 13), and from the car behind they were gone: they are widened before.
            one = Image.new("L", (900, 900), 0)
            ImageDraw.Draw(one).text((100, 150 - box[1]), "I", font=font, fill=255)
            stem = int((np.asarray(one)[150 + tall // 2] > 127).sum())      # the drawn stroke: the font's own box counts the room beside it too
            n = round((UPRIGHT * cap * strip.width - stem * wide) / (wide - UPRIGHT * cap)) + 1
            if n > 1:
                strip = Image.fromarray(ndi.grey_dilation(np.pad(np.asarray(strip), ((0, 0), (n // 2, n // 2))), size=(1, n)))
            w = wide * self.k * self.FINE
        strip = strip.resize((max(1, round(w)), max(1, round(strip.height * f))), Image.LANCZOS)

        def draw(im, d):
            cx, cy = self.spot(x, y)
            im.paste(strip, (round(cx - strip.width / 2), round(cy - strip.height / 2)))
        return self.mask(draw)

    def disc(self, x, y, r, stretch=0.0):
        def draw(im, d):
            a, b = self.spot(x - r - stretch, y + r), self.spot(x + r + stretch, y - r)
            d.rounded_rectangle((*a, *b), r * self.k * self.FINE, fill=255)
        return self.mask(draw)

    def box(self, x, y, w, h, r):
        def draw(im, d):
            a, b = self.spot(x - w / 2, y + h / 2), self.spot(x + w / 2, y - h / 2)
            d.rounded_rectangle((*a, *b), r * self.k * self.FINE, fill=255)
        return self.mask(draw)


def screws(kind):
    """Where the two screws sit (millimetres)."""
    return [(-88.9, 60.3), (88.9, 60.3)] if kind == "us" else [(-233.0, 0.0), (233.0, 0.0)]


def picture(kind, text, ground, ink, seed):
    """The sheet of one car's plates: base colour (linear), normal, occlusion, roughness, metal. Beside the plate it holds a patch of black plastic for the frame and
    one of zinc for the screws, so that a car's plates are one material."""
    f = Face(kind)
    d, k, W, H = f.d, f.k, f.W, f.H
    X, Y = np.meshgrid((np.arange(W) + 0.5) / k - d["w"] / 2, d["h"] / 2 - (np.arange(H) + 0.5) / k)
    soft = lambda a, mm: ndi.gaussian_filter(a, mm * k)
    scale = 1000.0 / (1000.0 * k) * 1000.0                          # noise() counts cycles a metre at 1 mm a texel; here a texel is 1/k mm
    n = lambda beta, s, low, high, along=1.0, across=1.0: noise(H, W, beta, seed * 100 + s, low / k, high / k, along, across).astype(np.float32)
    if kind == "us":
        chars = f.text(text, d["cap"], 0.0, -5.0, 820, 0.10, d["wide"])
        small = np.maximum(f.text("GRUDGE COUNTY", 10.5, 0.0, 60.0, 700, 0.14), f.text("WHERE ROADS LOOP", 7.6, 0.0, -60.5, 600, 0.22))
        tabs = [(f.box(-126.0, 58.0, 25.0, 19.0, 1.2), (0.60, 0.20, 0.010), "DEC", -126.0), (f.box(126.0, 58.0, 25.0, 19.0, 1.2), (0.60, 0.20, 0.010), "26", 126.0)]
        holes = [(-88.9, 60.3), (88.9, 60.3), (-88.9, -60.3), (88.9, -60.3)]
    else:
        chars = f.text(text, d["cap"], 0.0, 0.0, 820, 0.16, d["wide"])
        small = np.maximum(f.text("GRUDGE", 5.6, -233.0, 24.0, 700, 0.12), f.text("COUNTY", 5.6, -233.0, -24.0, 700, 0.12))
        tabs = [(f.disc(233.0, 25.0, 9.0), (0.60, 0.20, 0.010), "26", 233.0)]
        holes = screws(kind)
    bead = f.border(d["inset"], d["bead"], d["r"])
    # The press: slopes a good half millimetre wide; the sheet itself is never quite flat again.
    height = 1.3 * soft(chars, 0.55) + 0.75 * soft(bead, 0.5)
    height += 0.10 * n(1.6, 1, 4.0, 40.0) + 0.012 * n(1.0, 2, 60.0, 900.0)
    slots = np.zeros((H, W), np.float32)
    for x, y in holes:
        slots = np.maximum(slots, f.disc(x, y, 3.6, 4.5 if kind == "us" else 0.0))
    height -= 0.5 * soft(slots, 0.4)
    # The colours. The sheeting has yellowed a little and unevenly; ink sits on what stands proud, chipped where the edge is sharp.
    col = np.ones((H, W, 3), np.float32) * np.array(ground, np.float32) * (1.0 + 0.020 * n(1.2, 3, 3.0, 60.0))[..., None]
    if kind == "us":                                                  # a paler band behind the top line, as if the sheet had been printed twice
        band = step(Y, 43.0, 45.0)[..., None] * 0.10
        col = col * (1.0 - band) + np.array(ink, np.float32) * band
    rough = 0.30 + 0.03 * n(1.0, 4, 20.0, 400.0)                       # with FILM the glossy film of the road signs' sheeting (built.py)
    metal = np.zeros((H, W), np.float32)
    for m, tint, word, x in tabs:
        col = col * (1 - m[..., None]) + np.array(tint, np.float32) * m[..., None]
        w = f.text(word, 8.0 if len(word) < 3 else 6.6, x, 58.0 if kind == "us" else 25.0, 800, 0.08)[..., None]
        col = col * (1 - w) + np.array(BLACK, np.float32) * w
        height += 0.10 * soft(m, 0.15)
    paint = np.array(ink, np.float32) * (1.0 + 0.10 * n(1.0, 5, 10.0, 300.0))[..., None]
    col = col * (1 - 0.96 * small[..., None]) + paint * 0.96 * small[..., None]
    top = step(soft(chars, 0.30), 0.42, 0.72)
    rim = top * (1.0 - step(soft(chars, 1.1), 0.55, 0.93))            # near the edge of a character
    grain = n(0.6, 6, 80.0, 1500.0)
    chip = step(grain + 1.7 * rim, 2.75, 3.05) * top
    scuff = step(n(0.8, 7, 30.0, 900.0, 0.25, 1.0) + 0.5 * n(1.3, 8, 5.0, 40.0), 2.6, 3.4) * top * 0.5
    worn = np.clip(chip + scuff, 0, 1)
    ink_on = top * (1.0 - worn)
    col = col * (1 - ink_on[..., None]) + paint * ink_on[..., None]
    if kind == "eu":                                                  # the border of the long plate is painted too
        b = step(soft(bead, 0.25), 0.45, 0.75) * (1.0 - step(grain, 2.3, 2.7))
        col = col * (1 - b[..., None]) + paint * b[..., None]
        ink_on = np.maximum(ink_on, b)
    rough = rough + 0.05 * ink_on
    bare = step(grain + 1.1 * rim + 1.6 * step(soft(bead, 0.3), 0.6, 0.95), 3.25, 3.6)
    alu = np.array((0.60, 0.605, 0.61), np.float32)
    col = col * (1 - bare[..., None]) + alu * bare[..., None]
    metal = np.maximum(metal, bare)
    rough = rough * (1 - bare) + 0.40 * bare
    # What the road leaves: fine dust all over, thick along the lower edge, held by the lower flanks of the border; rust runs from the screws.
    fall = Y + d["h"] / 2
    streak = n(0.9, 9, 12.0, 260.0, 1.0, 11.0)
    lies = 0.05 + 0.02 * n(1.0, 10, 5.0, 90.0) + 0.62 * np.exp(-np.maximum(fall - 3.0 - 2.5 * streak, 0.0) / (9.0 + 2.0 * n(1.2, 11, 4.0, 30.0)))
    lies += 0.20 * step(streak, 1.0, 2.2) * np.exp(-fall / 45.0) + 0.25 * np.maximum(soft(height, 1.6) - height, 0.0) / 1.3
    lies = np.clip(lies, 0.0, 0.85)
    for x, y in screws(kind):
        run = np.exp(-((X - x - 0.8 * np.sin(Y * 0.11)) / 2.4) ** 2) * step(y - 3.0 - Y, 0.0, 4.0) * np.exp(-np.maximum(y - Y, 0.0) / 17.0) * (0.75 + 0.25 * streak)
        run = np.clip(0.42 * run, 0, 0.6)[..., None]
        col = col * (1 - run) + np.array((0.17, 0.062, 0.018), np.float32) * run
    col = col * (1 - lies[..., None]) + np.array((0.27, 0.225, 0.175), np.float32) * lies[..., None]
    rough = rough * (1 - lies) + 0.90 * lies
    metal = metal * (1 - lies)
    hole = step(slots, 0.35, 0.65)
    col, rough = col * (1 - hole[..., None]) + 0.010 * hole[..., None], rough * (1 - hole) + 0.9 * hole
    shade = np.clip(1.0 - 0.55 * np.maximum(soft(height, 2.2) - height, 0.0) / 1.3, 0.5, 1.0) * (1 - 0.8 * hole)
    # The patches beside the plate: black plastic, zinc.
    out = {}
    for name, (x0, y0, x1, y1) in patches(kind).items():
        x0, y0, x1, y1 = (round(v) for v in (x0 * W, y0 * H, x1 * W, y1 * H))
        g = grain[y0:y1, x0:x1]
        c, r, m = (((0.018, 0.018, 0.0185), 0.55, 0.0) if name == "plastic" else ((0.46, 0.455, 0.44), 0.42, 1.0))
        dust = np.linspace(0.05, 0.34, y1 - y0)[:, None] if name == "plastic" else np.full((y1 - y0, 1), 0.10)
        col[y0:y1, x0:x1] = (np.array(c, np.float32) * (1 + 0.06 * g[..., None])) * (1 - dust[..., None]) + np.array((0.27, 0.225, 0.175), np.float32) * dust[..., None]
        rough[y0:y1, x0:x1], metal[y0:y1, x0:x1], shade[y0:y1, x0:x1] = r + 0.03 * g + 0.3 * dust, m * (1 - dust), 1.0
        height[y0:y1, x0:x1] = 0.010 * g
        if name == "zinc":                                             # a cross-head: two slots across the middle
            yy, xx = np.mgrid[0:y1 - y0, 0:x1 - x0]
            u, v = (xx + 0.5) / (x1 - x0) * 2 - 1, (yy + 0.5) / (y1 - y0) * 2 - 1
            u, v = u * math.cos(0.5) - v * math.sin(0.5), u * math.sin(0.5) + v * math.cos(0.5)
            cross = np.maximum(step(0.40 - np.abs(u), 0, 0.06) * step(0.085 - np.abs(v), 0, 0.05), step(0.40 - np.abs(v), 0, 0.06) * step(0.085 - np.abs(u), 0, 0.05))
            edge = step(np.hypot(u, v), 0.62, 0.74)
            col[y0:y1, x0:x1] *= (1 - 0.93 * cross - 0.35 * edge * (1 - cross))[..., None]
            rough[y0:y1, x0:x1] += 0.3 * cross
            height[y0:y1, x0:x1] -= 0.9 * ndi.gaussian_filter(cross, 1.2)
    gx, gy = np.gradient(height, axis=1) * k, np.gradient(height, axis=0) * k
    normal = np.dstack([-gx, gy, np.ones_like(gx)])
    normal /= np.linalg.norm(normal, axis=2, keepdims=True)
    out["base"] = np.clip(col, 0, 1)
    out["orm"] = np.clip(np.dstack([shade, rough, metal]), 0, 1)
    out["normal"] = normal * 0.5 + 0.5
    return out


def patches(kind):
    """The places of the frame's plastic and of the screws' zinc on the sheet, in its own coordinates (u0, v0, u1, v1; v down)."""
    d = KINDS[kind]
    W, H = d["sheet"]
    right, below = (d["w"] * d["k"] + 6) / W, (d["h"] * d["k"] + 6) / H
    if kind == "us":
        return {"plastic": (right, 0.02, 0.998, 0.60), "zinc": (right, 0.70, right + 84 / W, 0.70 + 84 / H)}
    return {"plastic": (0.05, below, 0.80, 0.995), "zinc": (right - 0.044, below + 0.012, right - 0.044 + 80 / W, below + 0.012 + 80 / H)}


def srgb(a):
    return np.where(a <= 0.0031308, a * 12.92, 1.055 * np.maximum(a, 1e-9) ** (1 / 2.4) - 0.055)


def packed(a, colour=False):
    """The bytes of a picture as a glTF file carries it."""
    b = io.BytesIO()
    Image.fromarray((np.clip(srgb(a) if colour else a, 0, 1) * 255 + 0.5).astype(np.uint8)).save(b, "JPEG", quality=94, subsampling=0)
    return b.getvalue()


# --- meshes ---------------------------------------------------------------------------------------------------------------------------------------------------------------
unit = lambda v: v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)


class Mesh:
    """Triangles with normals, texture coordinates and a vertex colour, all of one material."""

    def __init__(self):
        self.p, self.n, self.uv, self.c, self.t, self.count = [], [], [], [], [], 0

    def add(self, p, n, uv, t, c=1.0):
        p = np.asarray(p, float).reshape(-1, 3)
        self.p.append(p)
        self.n.append(unit(np.asarray(n, float).reshape(-1, 3)))
        self.uv.append(np.asarray(uv, float).reshape(-1, 2))
        c = np.asarray(c, float)
        self.c.append(np.broadcast_to(c[..., None] if c.ndim == 1 else c, (len(p), 3)).copy() if c.ndim < 2 else c)
        self.t.append(np.asarray(t, np.int64).reshape(-1, 3) + self.count)
        self.count += len(p)
        return self

    def strip(self, rings, normals, uv, c=1.0, closed=True):
        """A skin over rings[i][j] (i along a profile, j round it)."""
        a, m = np.asarray(rings, float).shape[:2]
        i, j = np.meshgrid(np.arange(a - 1), np.arange(m if closed else m - 1), indexing="ij")
        q, e = i * m + j, i * m + (j + 1) % m
        t = np.concatenate([np.stack([q, e, e + m], -1).reshape(-1, 3), np.stack([q, e + m, q + m], -1).reshape(-1, 3)])
        return self.add(rings, normals, uv, t, np.asarray(c, float).reshape(-1) if np.ndim(c) == 2 else c)

    def arrays(self):
        return np.concatenate(self.p), np.concatenate(self.n), np.concatenate(self.uv), np.concatenate(self.c), np.concatenate(self.t)

    def placed(self, m):
        """The same mesh moved by a 4 x 4 matrix without shear."""
        out = Mesh()
        p, n, uv, c, t = self.arrays()
        out.add(p @ m[:3, :3].T + m[:3, 3], n @ m[:3, :3].T, uv, t, c)
        return out


def outline(w, h, r, e=0.0, corner=10):
    """A rounded rectangle, anticlockwise from its right side: points and outward normals; e: moved outward."""
    a = np.concatenate([np.linspace(q * 90, q * 90 + 90, corner) for q in range(4)]) * math.pi / 180
    n = np.stack([np.cos(a), np.sin(a)], 1)
    c = np.repeat(np.array([(1, 1), (-1, 1), (-1, -1), (1, -1)], float) * (w / 2 - r, h / 2 - r), corner, 0)
    return c + n * max(r + e, 0.15), n


def swept(mesh, w, h, r, profile, patch, shade=None):
    """A bead run round a rounded rectangle: profile = (e outward, height) from the inside over the top to the outside; every edge hard."""
    u0, v0, u1, v1 = patch
    for i in range(len(profile) - 1):
        (e0, z0), (e1, z1) = profile[i], profile[i + 1]
        (a, n), (b, _) = outline(w, h, r, e0), outline(w, h, r, e1)
        s = unit(np.array([z0 - z1, e1 - e0]))                          # the segment turned by a quarter to the left: out of the bead
        normal = np.c_[n * s[0], np.full(len(n), s[1])] * (1 if s @ np.array([0.0, 1.0]) >= -1e-9 else 1)
        rings = np.stack([np.c_[a, np.full(len(a), z0)], np.c_[b, np.full(len(b), z1)]])
        uv = np.stack([np.c_[u0 + (u1 - u0) * (q[:, 0] / w * 0.94 + 0.5), v0 + (v1 - v0) * (0.5 - q[:, 1] / h * 0.9)] for q in (a, b)])
        c = np.ones((2, len(a))) if shade is None else np.repeat(np.array([[shade[i]], [shade[i + 1]]]), len(a), 1)
        mesh.strip(rings[::-1], np.stack([normal, normal]), uv[::-1], c[::-1])


def lathe(mesh, profile, middle, patch, segments=28):
    """A turned part round its axis at middle: profile = (radius, height) from outside in; planar texture coordinates across the patch."""
    a = np.linspace(0, 2 * math.pi, segments, endpoint=False)
    ring = np.stack([np.cos(a), np.sin(a)], 1)
    big = max(q[0] for q in profile)
    u0, v0, u1, v1 = patch
    p = np.array(profile, float)
    d = np.gradient(p, axis=0)
    n2 = unit(np.stack([d[:, 1], -d[:, 0]], 1))
    rings = np.stack([np.c_[ring * r + np.array(middle), np.full(segments, z)] for r, z in p])
    normals = np.stack([np.c_[ring * q[0], np.full(segments, q[1])] for q in n2])
    uv = np.stack([np.c_[u0 + (u1 - u0) * (0.5 + 0.5 * ring[:, 0] * r / big), v0 + (v1 - v0) * (0.5 - 0.5 * ring[:, 1] * r / big)] for r, _ in p])
    mesh.strip(rings, normals, uv)


def plate(kind, size=1.0, skirt=14.0):
    """One plate in its frame, millimetres: x right, y up, z towards the one who reads it; the sheet's front is z = 0."""
    d = KINDS[kind]
    w, h, r = d["w"], d["h"], d["r"]
    W, H = d["sheet"]
    mesh = Mesh()
    at = lambda q: np.c_[(q[:, 0] + w / 2) * d["k"] / W, (h / 2 - q[:, 1]) * d["k"] / H]
    edge, _ = outline(w, h, r, -1.2)
    p = np.r_[[(0.0, 0.0)], edge]
    m = len(edge)
    j = np.arange(m)
    mesh.add(np.c_[p, np.zeros(len(p))], np.tile((0, 0, 1.0), (len(p), 1)), at(p), np.stack([np.zeros(m, int), 1 + j, 1 + (j + 1) % m], 1))
    a, n = outline(w, h, r, -1.2)
    b, _ = outline(w, h, r, 0.0)
    mesh.strip(np.stack([np.c_[b, np.full(m, -0.7)], np.c_[a, np.zeros(m)]]), np.stack([np.c_[n, np.full(m, 0.5)], np.c_[n * 0.25, np.ones(m)]]), np.stack([at(b * 0.998), at(a)]))
    where = patches(kind)
    lip = 2.2 if kind == "us" else 1.6
    swept(mesh, w, h, r, [(-lip, 0.05), (-lip, 1.7), (-lip + 0.7, 2.4), (2.6, 2.4), (3.5, 1.5), (3.5, -skirt)], where["plastic"], [0.8, 1.0, 1.0, 1.0, 1.0, 0.55])
    for x, y in screws(kind):
        lathe(mesh, [(7.4, 0.05), (7.3, 0.9), (6.3, 1.1), (5.6, 1.2), (5.3, 2.3), (4.2, 3.2), (2.4, 3.7), (0.05, 3.85)], (x, y), where["zinc"])
    if size != 1.0:
        mesh = mesh.placed(np.diag([size, size, 1.0, 1.0]))
    return mesh


# --- the car --------------------------------------------------------------------------------------------------------------------------------------------------------------
class Car:
    """The game's model of a car as triangles in its own frame (metres, x right, y up, z back), without what a rule drops."""

    def __init__(self, key, rules=(), path=None):
        import re
        doc, blob = load(path or os.path.join(MODELS, f"{key}.glb"))
        worlds, parents = world_matrices(doc)
        tri, node, material, uv = [], [], [], []
        self.names = []
        for i, m in worlds.items():
            if "mesh" not in doc["nodes"][i]:
                continue
            up, k = [], i
            while k is not None:
                up.append(doc["nodes"][k].get("name", ""))
                k = parents.get(k)
            for p in doc["meshes"][doc["nodes"][i]["mesh"]]["primitives"]:
                name = doc["materials"][p["material"]].get("name", "") if "material" in p else ""
                q = read_accessor(doc, blob, p["attributes"]["POSITION"]).astype(float) @ m[:3, :3].T + m[:3, 3]
                t = read_accessor(doc, blob, p["indices"]).astype(np.int64).ravel() if "indices" in p else np.arange(len(q))
                t = t[: len(t) // 3 * 3].reshape(-1, 3)
                t = t[:, ::-1] if np.linalg.det(m[:3, :3]) < 0 else t
                q = q[t]
                keep = np.ones(len(q), bool)
                if not any(re.fullmatch(r"Wheel\d", n) for n in up):
                    for rule in rules:
                        if "node" in rule and not any(re.search(rule["node"], n) for n in up) or "material" in rule and not re.search(rule["material"], name):
                            continue
                        hit = np.ones(len(q), bool)
                        if "box" in rule:
                            low, high = np.array(rule["box"], float)
                            hit = ((q.mean(1) >= low) & (q.mean(1) <= high)).all(1)
                        keep &= ~hit
                tri.append(q[keep])
                node.append(np.full(int(keep.sum()), len(self.names)))
                self.names.append(("/".join(reversed(up)), name))
        self.doc, self.blob, self.worlds, self.parents = doc, blob, worlds, parents
        self.tri, self.node = np.concatenate(tri), np.concatenate(node)
        self.wheels = {w: worlds[i][:3, 3] for i in worlds for w in range(4) if doc["nodes"][i].get("name") == f"Wheel{w}"}

    def flat_parts(self, w, tyre):
        """The parts of a wheel in plain materials (one value, no picture), tyre left out: [(the material, a Mesh round the hub)], one a material."""
        import re
        found = {}
        for i, m in self.worlds.items():
            up, k = [], i
            while k is not None:
                up.append(self.doc["nodes"][k].get("name", ""))
                k = self.parents.get(k)
            if f"Wheel{w}" not in up or "mesh" not in self.doc["nodes"][i]:
                continue
            for p in self.doc["meshes"][self.doc["nodes"][i]["mesh"]]["primitives"]:
                look = self.doc["materials"][p["material"]] if "material" in p else {}
                name, pbr = look.get("name", ""), look.get("pbrMetallicRoughness", {})
                if not name or name.startswith("GLP_") or any(k in pbr for k in ("baseColorTexture", "metallicRoughnessTexture")) or "normalTexture" in look or "extensions" in look:
                    continue
                if re.search(r"tyre|tire|pneu|rubber", name, re.IGNORECASE) or tyre and re.search(tyre.get("material", "$^"), name) or tyre and any(re.search(tyre.get("node", "$^"), q) for q in up):
                    continue
                q = read_accessor(self.doc, self.blob, p["attributes"]["POSITION"]).astype(float) @ m[:3, :3].T + m[:3, 3] - self.wheels[w]
                n = read_accessor(self.doc, self.blob, p["attributes"]["NORMAL"]).astype(float) @ np.linalg.inv(m[:3, :3])
                t = read_accessor(self.doc, self.blob, p["indices"]).astype(np.int64).ravel() if "indices" in p else np.arange(len(q))
                t = t[: len(t) // 3 * 3].reshape(-1, 3)
                t = t[:, ::-1] if np.linalg.det(m[:3, :3]) < 0 else t
                used = np.unique(t)
                back = np.zeros(len(q), np.int64)
                back[used] = np.arange(len(used))
                found.setdefault(p["material"], (look, Mesh()))[1].add(q[used], n[used], np.zeros((len(used), 2)), back[t])
        return list(found.values())

    def pick(self, node=None, material=None, low=None, high=None):
        import re
        good = np.array([(node is None or any(re.search(node, q) for q in a.split("/"))) and (material is None or bool(re.search(material, b))) for a, b in self.names])
        g = good[self.node]
        c = self.tri.mean(1)
        if low is not None:
            g &= (c >= np.array(low)).all(1) & (c <= np.array(high)).all(1)
        return g

    def skin(self, x0, x1, y0, y1, rear, cell=0.004, only=None):
        """The outermost surface over a rectangle, seen straight on: z at the middles of a grid (nan: nothing there)."""
        s = 1.0 if rear else -1.0
        W, H = max(2, round((x1 - x0) / cell)), max(2, round((y1 - y0) / cell))
        q = self.tri if only is None else self.tri[only]
        near = (q[..., 0].max(1) > x0) & (q[..., 0].min(1) < x1) & (q[..., 1].max(1) > y0) & (q[..., 1].min(1) < y1) & (q[..., 2].mean(1) * s > 0)
        q = q[near]
        gx, gy = np.meshgrid(x0 + (np.arange(W) + 0.5) * (x1 - x0) / W, y1 - (np.arange(H) + 0.5) * (y1 - y0) / H)
        best = np.full((H, W), -np.inf)
        a, b, c = q[:, 0], q[:, 1], q[:, 2]
        area = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (c[:, 0] - a[:, 0]) * (b[:, 1] - a[:, 1])
        for i in np.flatnonzero(np.abs(area) > 1e-12):
            lo, hi = q[i].min(0), q[i].max(0)
            j0, j1 = np.searchsorted(gx[0], [lo[0], hi[0]])
            i0, i1 = np.searchsorted(-gy[:, 0], [-hi[1], -lo[1]])
            if j0 == j1 or i0 == i1:
                continue
            px, py = gx[i0:i1, j0:j1], gy[i0:i1, j0:j1]
            w1 = ((px - a[i, 0]) * (c[i, 1] - a[i, 1]) - (c[i, 0] - a[i, 0]) * (py - a[i, 1])) / area[i]
            w2 = ((b[i, 0] - a[i, 0]) * (py - a[i, 1]) - (px - a[i, 0]) * (b[i, 1] - a[i, 1])) / area[i]
            inside = (w1 >= -1e-6) & (w2 >= -1e-6) & (w1 + w2 <= 1 + 1e-6)
            z = (a[i, 2] + w1 * (b[i, 2] - a[i, 2]) + w2 * (c[i, 2] - a[i, 2])) * s
            best[i0:i1, j0:j1] = np.where(inside & (z > best[i0:i1, j0:j1]), z, best[i0:i1, j0:j1])
        return gx, gy, np.where(np.isfinite(best), best * s, np.nan)


def seat(car, kind, place, rear):
    """The matrix that sets a plate (millimetres) on the car, and how far its frame must reach back: it leans as the skin under it does on the average and stands
    clear of its highest place."""
    d, s = KINDS[kind], place.get("size", 1.0)
    w, h = d["w"] * s / 1000, d["h"] * s / 1000
    x, y = place["at"]
    side = 1.0 if rear else -1.0
    low, high = place.get("over", (y - h / 2 - 0.003, y + h / 2 + 0.003))   # over: only this height carries it (a bumper stands before its foot)
    gx, gy, z = car.skin(x - w / 2 - 0.003, x + w / 2 + 0.003, low, high, rear)
    if place.get("hung"):                                             # below a bumper: upright, a little behind the bumper's face
        gx, gy, z2 = car.skin(x - w / 2, x + w / 2, y + h / 2 + 0.005, y + h / 2 + 0.045, rear)
        lean, face = 0.0, float(np.nanmedian(z2) * side) - 0.012
        gap = 0.010
    else:
        good = np.isfinite(z)
        v = z[good] * side
        good_y = gy[good] - y
        lean = float(np.polyfit(good_y, v, 1)[0]) if good.sum() > 50 else 0.0
        lean = math.tan(math.radians(place["lean"])) if "lean" in place else float(np.clip(lean, -0.45, 0.45))
        rest = v - lean * good_y
        # The highest place, but for the odd texel: the plate rests on it.
        face = float(np.quantile(rest, 0.998)) + 0.0025
        gap = face - float(np.quantile(rest, 0.02))
    up = unit(np.array([0.0, 1.0, lean * side]))
    right = np.array([side, 0.0, 0.0])
    out = np.cross(right, up)
    m = np.eye(4)
    m[:3, :3] = np.stack([right, up, out], 1) * 0.001
    m[:3, 3] = (x, y, face * side)
    return m, 1000 * gap, math.degrees(math.atan(lean))


def build(key):
    """The car's plates: a mesh in the car's frame (metres), its maps and the rules for the old model's own plate."""
    said = CARS[key]
    car = Car(key, said.get("drop", ()))
    mesh = Mesh()
    for end in ("rear", "front"):
        if end not in said:
            continue
        place = said[end]
        m, gap, lean = seat(car, said["kind"], place, end == "rear")
        one = plate(said["kind"], place.get("size", 1.0), min(max(gap + 3.0, 5.0), 45.0))
        p, n, uv, c, t = one.placed(np.diag([1.0, 1.0, 1.0, 1.0])).arrays()
        mesh.add(p @ m[:3, :3].T + m[:3, 3], n @ m[:3, :3].T, uv, t, c)
        print(f"{key}: {end} plate {KINDS[said['kind']]['w'] * place.get('size', 1.0):.0f} mm wide at {m[:3, 3].round(3).tolist()}, leans {lean:.1f} degrees, its frame reaches {gap:.0f} mm back")
    maps = picture(said["kind"], said["text"], said["ground"], said["ink"], sum(ord(c) * (i + 3) for i, c in enumerate(key)) % 997)
    return mesh, maps, list(said.get("drop", ()))


# --- the file -------------------------------------------------------------------------------------------------------------------------------------------------------------
class File:
    """A glTF file of parts for a car's outside."""

    def __init__(self):
        self.doc = {"asset": {"version": "2.0", "generator": "car_plates.py"}, "scene": 0, "scenes": [{"nodes": []}], "nodes": [], "meshes": [], "materials": [], "accessors": [], "bufferViews": []}
        self.blob = bytearray()

    def view(self, data, target=None):
        self.blob += b"\0" * (-len(self.blob) % 4)
        v = {"buffer": 0, "byteOffset": len(self.blob), "byteLength": len(data)}
        if target:
            v["target"] = target
        self.blob += data
        self.doc["bufferViews"].append(v)
        return len(self.doc["bufferViews"]) - 1

    def image(self, a, colour=False):
        for key in ("images", "textures", "samplers"):
            self.doc.setdefault(key, [])
        if not self.doc["samplers"]:
            self.doc["samplers"].append({"magFilter": 9729, "minFilter": 9987, "wrapS": 10497, "wrapT": 10497})
        self.doc["images"].append({"bufferView": self.view(packed(a, colour)), "mimeType": "image/jpeg"})
        self.doc["textures"].append({"source": len(self.doc["images"]) - 1, "sampler": 0})
        return {"index": len(self.doc["textures"]) - 1}

    def material(self, name, maps=None, base=(1, 1, 1), metal=1.0, rough=1.0, specular=None):
        m = {"name": name, "pbrMetallicRoughness": {"baseColorFactor": [*(float(v) for v in base), 1.0], "metallicFactor": metal, "roughnessFactor": rough}}
        if maps:
            orm = self.image(maps["orm"])
            m["pbrMetallicRoughness"].update(baseColorTexture=self.image(maps["base"], True), metallicRoughnessTexture=orm)
            m["occlusionTexture"] = dict(orm)
            if "normal" in maps:
                m["normalTexture"] = self.image(maps["normal"])
        if specular is not None:                                       # the engine's importer takes the factor as its own Specular (0.5 is plastic)
            m["extensions"] = {"KHR_materials_specular": {"specularFactor": specular}}
            self.doc["extensionsUsed"] = ["KHR_materials_specular"]
        self.doc["materials"].append(m)
        return len(self.doc["materials"]) - 1

    def copied(self, look):
        """A plain material of the model's own, once."""
        name = look["name"]
        for i, m in enumerate(self.doc["materials"]):
            if m["name"] == name:
                return i
        self.doc["materials"].append(json.loads(json.dumps(look)))
        return len(self.doc["materials"]) - 1

    def accessor(self, a, kind, component, target, bounds=False):
        a = np.ascontiguousarray(a)
        v = {"bufferView": self.view(a.tobytes(), target), "componentType": component, "count": len(a), "type": kind}
        if bounds:
            v.update(min=[float(q) for q in a.min(0)], max=[float(q) for q in a.max(0)])
        self.doc["accessors"].append(v)
        return len(self.doc["accessors"]) - 1

    def mesh(self, name, pieces):
        """pieces: [(Mesh, material)]."""
        primitives = []
        for mesh, material in pieces:
            p, n, uv, c, t = mesh.arrays()
            primitives.append({"attributes": {"POSITION": self.accessor(p.astype(np.float32), "VEC3", 5126, 34962, True), "NORMAL": self.accessor(n.astype(np.float32), "VEC3", 5126, 34962),
                                              "TEXCOORD_0": self.accessor(uv.astype(np.float32), "VEC2", 5126, 34962), "COLOR_0": self.accessor(np.c_[c, np.ones(len(c))].astype(np.float32), "VEC4", 5126, 34962)},
                               "indices": self.accessor(t.astype(np.uint32).reshape(-1, 1), "SCALAR", 5125, 34963), "material": material})
        self.doc["meshes"].append({"name": name, "primitives": primitives})
        return len(self.doc["meshes"]) - 1

    def node(self, name, mesh=None, matrix=None, children=(), top=True):
        n = {"name": name}
        if mesh is not None:
            n["mesh"] = mesh
        if matrix is not None:
            n["matrix"] = [float(v) for v in np.asarray(matrix).T.ravel()]
        if children:
            n["children"] = list(children)
        self.doc["nodes"].append(n)
        if top:
            self.doc["scenes"][0]["nodes"].append(len(self.doc["nodes"]) - 1)
        return len(self.doc["nodes"]) - 1

    def save(self, path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        save(path + ".part", self.doc, self.blob)
        os.replace(path + ".part", path)                              # never a half-written file where cars_join.py looks


def wanted(cars):
    """The keys of the command line (none: all) and the folder to=<folder> (a trial beside the game's own files)."""
    to = [a[3:] for a in sys.argv[1:] if a.startswith("to=")]
    return [a for a in sys.argv[1:] if not a.startswith("to=")] or cars, to[0] if to else OUT


def main():
    keys, out = wanted(list(CARS))
    for key in keys:
        mesh, maps, drop = build(key)
        f = File()
        f.node("Body_Plates", f.mesh("Body_Plates", [(mesh, f.material("CarPlate", maps, specular=FILM))]))
        f.save(os.path.join(out, f"{key}.glb"))
        json.dump({"drop": drop}, open(os.path.join(out, f"{key}.json"), "w", encoding="utf-8"), indent=1)


if __name__ == "__main__":
    main()
