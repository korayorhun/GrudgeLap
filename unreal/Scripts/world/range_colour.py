"""The far land's base colour: Sentinel-2's surface reflectance with the image's light taken out, sharpened by the aerial photographs of the same week.

Usage: python -I range_colour.py base        work/base_{r,g,b}.npy (linear, float16) and work/class.npy on 8 m cells
       python -I range_colour.py near far    Import/World/Range/range_near.png (3 m a texel) and range_far.png (6 m), 8192 square, sRGB
       python -I range_colour.py trees       both again from work/flat_{near,far}.npy, the pictures before their woods were stood up (three minutes each)
       python -I range_colour.py horizon     Import/World/Range/range_horizon.png (32 m), 4096 square: the land beyond

Why it is done so. The satellite gives true reflectances but 10 m pixels; its processor has divided out the sunlight with a coarse elevation model, so big slopes
are even already while ribs and gullies of 10 to 100 m still carry their light, and what lay in cast shadow stayed dark. Both are taken out here with the lidar's
slopes, by amounts measured on the rock itself, scale by scale (SHADING). The photographs (0.6 m, two days earlier, the same snow) bring everything finer: their
tone curve was measured against the satellite (CURVE), their light is divided out as far as the mesh will draw it again, and only their ratio to their own blur
is used, so the colours stay the satellite's.
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from range_prep import *
from PIL import Image

# How much of the light's contrast is to be divided out of the satellite's reflectances, by scale (Gaussian radii of 1.5, 3, 6 and 12 cells of 8 m; the last number:
# the light on slopes of 100 m and more, 0 on level ground). Finer scales: the slope of log reflectance on log light within the scale. The last: from tables of the
# reflectance by the light. On steep bare rock the processor took out far too much there (0.25 where the light is 0.6 of level ground's, 0.165 where it is 1.1):
# put back, or the big ribs lose their shape. Woods came out even. On the gentle hills in the east the fine light is still there in full.
SCALES = (1.5, 3.0, 6.0, 12.0)
SHADING = {"rock": (0.40, 0.62, 0.60, 0.20, -0.65),
           "steep woods": (0.38, 0.45, 0.32, 0.0, 0.0), "gentle woods": (0.38, 0.50, 0.55, 0.30, 0.0),
           "steep grass": (0.31, 0.37, 0.29, -0.05, -0.40), "gentle grass": (0.80, 0.95, 0.80, 0.42, -0.05)}
# What is left of a reflectance in cast shadow: rock and snow, red green blue (medians over the range).
SHADOW_ROCK, SHADOW_SNOW = np.array([0.35, 0.43, 0.50], np.float32), np.array([0.51, 0.54, 0.56], np.float32)
# The photographs' tone curve: the pixel value that shows a given light (reflectance under their sun), medians over 1.5 million cells.
CURVE_LIGHT = (0.0, 0.012, 0.025, 0.05, 0.07, 0.09, 0.12, 0.15, 0.20, 0.25, 0.30, 0.40, 0.50, 0.60, 0.70, 0.95)
CURVE = ((0, 38, 67, 99, 125, 144, 162, 178, 194, 203, 209, 219, 226, 232, 236.5, 255),
         (0, 40, 69, 99, 130, 150, 169, 183, 196.5, 204.5, 210.5, 220.5, 228, 233.5, 237, 255),
         (0, 42, 70, 105, 126, 144, 166, 181, 194, 201.5, 207, 217, 223.5, 228.5, 232, 255))
# From the satellite's three narrow bands to the eye's red, green and blue: half their plain use, half the sRGB primaries' response to a spectrum drawn straight
# between the bands under daylight (the plain use makes plants too green, the straight spectrum too brown).
TO_RGB = 0.5 * np.eye(3) + 0.5 * np.array([[0.6366, 0.5754, -0.2120], [0.0106, 0.7146, 0.2748], [-0.0143, -0.3737, 1.3880]])


def light_left(level, plants, wood, steep, cell=8.0):
    """The part of the light's logarithm that is to be divided out (SHADING), on cells of the given size: scales finer than the cells are left out."""
    s = smooth(0.22, 0.42, ndimage.gaussian_filter(steep, 96.0 / cell))
    out = np.zeros_like(level)
    for k, radius in enumerate(SCALES + (None,)):
        if radius is not None and radius * 8.0 < 1.2 * cell:
            continue
        lower = ndimage.gaussian_filter(level, radius * 8.0 / cell) if radius is not None else 0.0
        part = {n: v[k] for n, v in SHADING.items()}
        trees = part["gentle woods"] + s * (part["steep woods"] - part["gentle woods"])
        grass = part["gentle grass"] + s * (part["steep grass"] - part["gentle grass"])
        green = grass + wood * (trees - grass)
        out += (level - lower) * (part["rock"] + plants * (green - part["rock"]))
        level = lower
    return out


def colours(bands, snow, plants, h, gx, gz, ndvi, water, dark):
    """Reflectances (red, green, blue last) to the colours a camera down in the valley sees: linear sRGB primaries."""
    # The air above the peaks is thinner than the processor took it for: snow and rock came out short of green and blue.
    high = smooth(300.0, 1300.0, h)[..., None]
    rgb = np.clip(bands * (1.0 + high * np.array([0.0, 0.05, 0.14], np.float32)), 0.004, 1.2)
    # Plants by the plain bands (photographs show them as green as that), the rest half by the eye's response.
    rgb = rgb @ TO_RGB.T.astype(np.float32) * (1 - plants[..., None]) + rgb * plants[..., None]
    # Granite and gneiss: a grey hardly warm, in the photographs from the air and from the ground alike.
    # Lower down only where it is steep (bare blocks among the woods), and never the red beds in the east.
    steep = np.hypot(gx, gz)
    high = np.maximum(smooth(250.0, 700.0, h), smooth(0.35, 0.60, steep) * smooth(100.0, 250.0, h)) * smooth(1.45, 1.25, rgb[..., 0] / rgb[..., 1])
    rock = (np.clip(1 - plants - snow - water, 0, 1) * high)[..., None]
    grey = rgb.mean(-1, keepdims=True)
    rgb = rgb + rock * (0.42 * (grey - rgb) + 0.05 * rgb)
    # Under the game's warm sun it came out pink beside two photographs, and dark beside their snow and woods: less red, and a seventh lighter in all.
    rgb = rgb * (1.0 + rock * np.array([0.095, 0.155, 0.13], np.float32))
    # Old snow with its dust: 0.6 to 0.8 and hardly yellow.
    rgb = rgb * (1 + snow[..., None] * np.array([0.28, 0.295, 0.325], np.float32))
    # Open slopes and flats: the satellite looks straight down on the soil between the brush and the grass; from the valley the plants hide it.
    grey = rgb.mean(-1, keepdims=True)
    flat = (smooth(420.0, 220.0, h) * smooth(0.30, 0.15, steep) * smooth(0.62, 0.42, ndvi) * (1 - water) * smooth(0.05, 0.07, grey[..., 0]))[..., None]
    rgb = rgb + flat * 0.75 * (grey * np.array([1.24, 1.26, 0.80], np.float32) - rgb)
    slope = (smooth(0.32, 0.46, ndvi) * smooth(0.85, 0.65, ndvi) * smooth(0.12, 0.25, steep) * smooth(1250.0, 1000.0, h) * (1 - snow) * (1 - water) * (1 - dark))[..., None]
    rgb = rgb + slope * 0.70 * (grey * np.array([1.02, 1.30, 0.68], np.float32) * 0.97 - rgb)
    # Conifers: beside the photographs a little too light.
    rgb = rgb * (1.0 - 0.12 * dark[..., None])
    return np.clip(rgb, 0.004, 0.86), flat[..., 0], slope[..., 0]


def light(sun, shade, sky, gx, gz, diffuse=0.16):
    """The image's light on each cell, 1 on level open ground."""
    cosine = np.clip((-gx * sun[0] + sun[1] - gz * sun[2]) / np.sqrt(gx ** 2 + gz ** 2 + 1), 0, 1)
    return (cosine * shade + diffuse * sky) / (sun[1] + diffuse)


def base():
    t0 = time.time()
    band = {k: np.asarray(load(k)).astype(np.float32) / 10000.0 for k in ("B04", "B03", "B02", "B08", "B11")}
    h, gx, gz, shade, sky = (np.asarray(load(k)) for k in ("h", "gx", "gz", "shade_s2", "sky"))
    ndvi = (band["B08"] - band["B04"]) / (band["B08"] + band["B04"] + 1e-3)
    ndsi = (band["B03"] - band["B11"]) / (band["B03"] + band["B11"] + 1e-3)
    dark = 1.0 - shade
    visible = (band["B04"] + band["B03"] + band["B02"]) / 3.0
    # Snow, also where it lies in shadow (dimmer, still far brighter in the visible than in the short infrared).
    snow = smooth(0.18, 0.42, ndsi) * smooth(0.22, 0.40, visible * (1.0 + 0.95 * dark)) * (h > 250)
    water = smooth(0.0, 0.15, (band["B03"] - band["B08"]) / (band["B03"] + band["B08"] + 1e-3)) * smooth(0.10, 0.05, band["B11"]) * (np.hypot(gx, gz) < 0.35)
    plants = smooth(0.25, 0.55, ndvi)
    wood = smooth(0.45, 0.62, ndvi) * smooth(0.075, 0.050, band["B03"]) * smooth(0.27, 0.20, band["B11"]) * (1 - water)
    print(f"classes {time.time() - t0:.0f} s: snow {100 * (snow > 0.5).mean():.1f} %, wood {100 * (wood > 0.5).mean():.1f} %, water {100 * (water > 0.5).mean():.1f} %", flush=True)

    # ---- the light left in the picture, scale by scale
    correction = light_left(np.log(light(scene_sun(), 1.0, sky, gx, gz)).astype(np.float32), plants, wood * (1 - snow), np.hypot(gx, gz))
    # Not in the shadow's own cells (their light is the sky's), nor on water.
    # Held in: along a sharp rib the pictures lie a few metres off the lidar, and a strong correction would leave a bright and a black rim there.
    factor = np.exp(-0.55 * np.tanh(correction / 0.55) * (1.0 - dark) * (1.0 - water))
    del correction
    print(f"light {time.time() - t0:.0f} s", flush=True)

    # ---- cast shadow: lifted by what the shadow takes on average, rock or snow; then the seam along its edge healed from both sides
    brightness = smooth(0.16, 0.30, visible)[..., None]
    left = SHADOW_ROCK + (SHADOW_SNOW - SHADOW_ROCK) * np.maximum(brightness, snow[..., None])
    left = 1.0 - dark[..., None] * (1.0 - left)
    rgb = np.stack([band["B04"], band["B03"], band["B02"]], -1) * factor[..., None] / np.maximum(left, 0.3)
    del left, brightness, factor
    edge = ndimage.binary_dilation((shade > 0.04) & (shade < 0.96), iterations=1) & (np.hypot(gx, gz) > 0.3)
    sure = ndimage.gaussian_filter((~edge).astype(np.float32), 1.6) + 1e-4
    for k in range(3):
        healed = ndimage.gaussian_filter(np.where(edge, 0, rgb[..., k]), 1.6) / sure
        rgb[..., k] = np.where(edge, 0.35 * rgb[..., k] + 0.65 * healed, rgb[..., k])
    del sure, healed
    # Bare rock is much alike over a hundred metres: what still stands out along ribs and shadows, neither snow nor plants, is light, and is drawn in.
    bare = (np.clip(1 - plants - snow - water, 0, 1) * smooth(150.0, 500.0, h)).astype(np.float32)
    lum = rgb.mean(-1)
    trust = bare * (~edge) * smooth(0.5, 0.9, shade) + 1e-4
    typical = ndimage.gaussian_filter(lum * trust, 7.0) / ndimage.gaussian_filter(trust, 7.0)
    stray = np.log(np.maximum(lum, 1e-3) / np.maximum(typical, 1e-3))
    enough = smooth(0.02, 0.10, ndimage.gaussian_filter(trust, 7.0))
    rgb *= np.exp((0.26 * np.tanh(stray / 0.26) - stray) * bare * enough)[..., None]
    del lum, trust, typical, stray, enough, bare, edge
    print(f"shadow {time.time() - t0:.0f} s", flush=True)

    rgb, flat, slope = colours(rgb, snow, plants, h, gx, gz, ndvi, water, wood)
    for k, name in enumerate("rgb"):
        np.save(os.path.join(WORK, f"base_{name}.npy"), rgb[..., k].astype(np.float16))
    rock = np.clip(1 - plants - snow - water, 0, 1)
    np.save(os.path.join(WORK, "class.npy"), (np.stack([snow, rock, wood, water], -1) * 255 + 0.5).astype(np.uint8))
    for name, m in (("snow", snow > 0.95), ("rock above 900 m", (rock > 0.9) & (h > 900)), ("wood", wood > 0.9), ("meadow and brush", (plants > 0.9) & (wood < 0.1) & (h > 200)), ("open slopes", slope > 0.8), ("flats", flat > 0.8)):
        v = rgb[m]
        print(f"  {name}: mean {v.mean(0).round(3)}, a tenth below {np.percentile(v[..., 1], 10):.3f}, a tenth above {np.percentile(v[..., 1], 90):.3f}")
    print(f"base done {time.time() - t0:.0f} s")


class Aerial:
    """The aerial photographs as light: linear, by the measured curve; and how green they are in the infrared's sense."""

    def __init__(self, kind):
        self.folder, index = folder_index("naip_2022")
        self.index = {k: m for k, m in index.items() if k.endswith("_" + kind)}
        self.table = np.stack([np.interp(np.arange(256), c, CURVE_LIGHT) for c in CURVE], 1).astype(np.float32)

    def sample(self, x, z):
        e, n = map_coords(np.asarray(x) + AIR_SHIFT[0], np.asarray(z) + AIR_SHIFT[1], 26912)
        out, known = np.zeros((len(z), len(x), 3), np.float32), np.zeros((len(z), len(x)), bool)
        green, t = np.zeros(known.shape, np.float32), np.empty(known.shape, np.float32)
        for k, m in self.index.items():
            r, c = (m["y0"] - n) / m["dy"] - 0.5, (e - m["x0"]) / m["dx"] - 0.5
            inside = (r > 0) & (c > 0) & (r < m["shape"][0] - 1) & (c < m["shape"][1] - 1) & ~known
            if not inside.any():
                continue
            r0, r1, c0, c1 = int(r[inside].min()), int(r[inside].max()) + 2, int(c[inside].min()), int(c[inside].max()) + 2
            a = np.asarray(np.load(os.path.join(self.folder, k + ".npy"), mmap_mode="r")[r0:r1, c0:c1])
            r, c = (r - r0).astype(np.float32), (c - c0).astype(np.float32)
            bilinear((a.max(-1) > 0).astype(np.float32), r, c, t)
            inside &= t > 0.999
            for b in range(3):
                bilinear(self.table[a[..., b], b], r, c, t)
                out[..., b][inside] = t[inside]
            red, infra = a[..., 0].astype(np.float32), a[..., 3].astype(np.float32)
            bilinear((infra - red) / (infra + red + 8.0), r, c, t)
            green[inside] = t[inside]
            known |= inside
        return out, known, green


class Relief:
    """Heights finer than the 8 m cells: the 2 m lidar on the range's faces, the 4 m one elsewhere."""

    def __init__(self):
        from range_land import lidar_sampler
        self.cliffs = lidar_sampler("dem_cliffs")
        self.real = np.load(os.path.join(WORK, "real4.npy"), mmap_mode="r")

    def sample(self, x, z):
        r, c = (z + SIDE) / 4.0, (x + SIDE) / 4.0
        r0, r1 = max(int(r[0]) - 1, 0), min(int(r[-1]) + 3, self.real.shape[0])
        c0, c1 = max(int(c[0]) - 1, 0), min(int(c[-1]) + 3, self.real.shape[1])
        R, C = np.repeat((r - r0)[:, None], len(x), 1).astype(np.float32), np.repeat((c - c0)[None], len(z), 0).astype(np.float32)
        h = bicubic(np.asarray(self.real[r0:r1, c0:c1]), R, C, np.empty(R.shape, np.float32))
        e, n = map_coords(x, z, 26912)
        fine = self.cliffs(e, n)
        known = np.isfinite(fine)
        if known.any():
            from range_land import BASE
            X, Z = np.meshgrid(x, z)
            fine = fine - BASE - ((X - CX) ** 2 + (Z - CZ) ** 2) / (2.0 * EARTH)
            h = np.where(known, fine, h).astype(np.float32)
        return h


def cells(name, x, z, order=1):
    """A layer of the 8 m cells at points x by z."""
    a = np.load(os.path.join(WORK, name + ".npy"), mmap_mode="r")
    r, c = (np.asarray(z) + SIDE) / 8 - 0.5, (np.asarray(x) + SIDE) / 8 - 0.5
    r0, r1 = max(int(r[0]) - 3, 0), min(int(r[-1]) + 5, M)
    c0, c1 = max(int(c[0]) - 3, 0), min(int(c[-1]) + 5, M)
    piece = np.asarray(a[r0:r1, c0:c1]).astype(np.float32)
    R = np.repeat((r - r0)[:, None], len(x), 1).astype(np.float32)
    C = np.repeat((c - c0)[None], len(z), 0).astype(np.float32)
    if piece.ndim == 3:
        return np.stack([bilinear(np.ascontiguousarray(piece[..., k]), R, C, np.empty(R.shape, np.float32)) for k in range(piece.shape[2])], -1)
    return (bicubic if order == 3 else bilinear)(piece, R, C, np.empty(R.shape, np.float32))


@nb.njit(parallel=True, fastmath=True)
def strata(x, y, z, out):
    """Noise in space, stretched along the level: about -1..1, bands of 14 and 33 m height, some 90 and 200 m long."""
    def h3(i, j, k):
        v = (i * 374761393 + j * 668265263 + k * 1274126177) & 0xFFFFFFFF
        v = ((v ^ (v >> 13)) * 1103515245) & 0xFFFFFFFF
        return ((v ^ (v >> 16)) & 0xFFFF) / 32767.5 - 1.0

    def value(a, b, c):
        i, j, k = math.floor(a), math.floor(b), math.floor(c)
        u, v, w = a - i, b - j, c - k
        u, v, w = u * u * (3 - 2 * u), v * v * (3 - 2 * v), w * w * (3 - 2 * w)
        i, j, k = int(i), int(j), int(k)
        total = 0.0
        for p in range(2):
            for q in range(2):
                for r in range(2):
                    total += h3(i + p, j + q, k + r) * (u if p else 1 - u) * (v if q else 1 - v) * (w if r else 1 - w)
        return total

    for i in nb.prange(x.shape[0]):
        for j in range(x.shape[1]):
            bend = 9.0 * value(x[i, j] / 140.0 + 7.3, y[i, j] / 160.0, z[i, j] / 140.0)
            a = value(x[i, j] / 90.0, (y[i, j] + bend) / 14.0, z[i, j] / 90.0)
            b = value(x[i, j] / 210.0 + 31.0, (y[i, j] + bend) / 33.0, z[i, j] / 210.0)
            out[i, j] = math.tanh(1.9 * (0.55 * a + 0.75 * b))
    return out


@nb.njit(parallel=True, fastmath=True)
def facets(x, y, z, gx, gz, size, high, tilt, salt, out_x, out_z, joint):
    """Broken rock: space is cut into blocks about `size` metres wide and size * high tall, and each block turns the land's slope (gx, gz) by a chance angle of up to
    `tilt` (radians), so that a wall is made of flat faces with sharp edges. Blocks in space, not in plan: in plan they would run down the walls like paint.
    The lidar has few echoes on a wall and draws it smooth; how strong the breaks must be was measured on a photograph (range_measure.py).
    joint: 1 on some of the borders between blocks (cracks), falling to 0 within about a texel."""
    n, m = gx.shape
    step = abs(x[0, 1] - x[0, 0])

    def pick(i, j, k, s):
        v = (i * 374761393 + j * 668265263 + k * 1274126177 + (s + salt) * 1610612741) & 0xFFFFFFFF
        v = ((v ^ (v >> 13)) * 1103515245) & 0xFFFFFFFF
        return ((v ^ (v >> 16)) & 0xFFFF) / 65536.0

    for i in nb.prange(n):
        for j in range(m):
            px, py, pz = x[i, j] / size, y[i, j] / (size * high), z[i, j] / size
            ci, cj, ck = int(math.floor(px)), int(math.floor(py)), int(math.floor(pz))
            best, second = 1e9, 1e9
            bi, bj, bk, oi, oj, ok = ci, cj, ck, ci, cj, ck
            for a in range(ci - 1, ci + 2):
                for b in range(cj - 1, cj + 2):
                    for c in range(ck - 1, ck + 2):
                        d = (a + pick(a, b, c, 1) - px) ** 2 + (b + pick(a, b, c, 2) - py) ** 2 + (c + pick(a, b, c, 3) - pz) ** 2
                        if d < best:
                            second, oi, oj, ok = best, bi, bj, bk
                            best, bi, bj, bk = d, a, b, c
                        elif d < second:
                            second, oi, oj, ok = d, a, b, c
            u, v = gx[i, j], gz[i, j]
            g = math.sqrt(u * u + v * v) + 1e-6
            down = (1 + g * g) * math.tan(tilt[i, j] * (2 * pick(bi, bj, bk, 4) - 1))
            along = math.sqrt(1 + g * g) * math.tan(1.3 * tilt[i, j] * (2 * pick(bi, bj, bk, 5) - 1))
            out_x[i, j] = u + (u * down - v * along) / g
            out_z[i, j] = v + (v * down + u * along) / g
            # A border is a crack or none along its whole length: the pair of blocks decides.
            crack = pick(bi + oi, bj + oj, bk + ok, 6)
            wide = (math.sqrt(second) - math.sqrt(best)) * size
            joint[i, j] = max(1.0 - wide / (1.3 * step), 0.0) if crack < 0.40 else 0.0
    return out_x, out_z


BLUR = 6.5                                        # metres: the satellite's own blur with that of the resampling


def paint(x, z, aerial, relief):
    """Linear colour at the texels x by z (their centres)."""
    step = x[1] - x[0]
    blurred = lambda a, metres: ndimage.gaussian_filter(a, metres / step)
    out = np.stack([cells("base_" + k, x, z, 3) for k in "rgb"], -1)
    photo, known, green = aerial.sample(x, z)
    photo = photo + 0.004
    # The photographs' light as the mesh will draw it again (8 m slopes, cast shadow); finer ribs and ledges stay in the picture.
    gx, gz, sky = cells("prep_gx", x, z), cells("prep_gz", x, z), cells("prep_sky", x, z)
    sun = sun_vector(*AIR_SUN)
    l = light(sun, cells("prep_shade_air", x, z), sky, gx, gz)
    kind = cells("class", x, z) / 255.0
    snow, rock, wood, water = (kind[..., k] for k in range(4))
    strength = 0.80 * (1.0 - 0.55 * wood) * (1 - water)       # less in the woods: their crowns turn every way
    even = photo / np.maximum(l, 0.05)[..., None] ** strength[..., None]
    sigma = BLUR / step
    weight = ndimage.gaussian_filter(known.astype(np.float32), sigma) + 1e-4
    blur = np.stack([ndimage.gaussian_filter(np.where(known, even[..., k], 0), sigma) / weight for k in range(3)], -1)
    ratio = even / np.maximum(blur, 1e-3)
    # One ratio for all colours (the brightness) on rock, a part of each colour's own among plants: green cushions, but no coloured rims along the shadows.
    own = (0.18 + 0.40 * (1.0 - np.clip(rock + snow, 0, 1)))[..., None]
    grey = (ratio * np.array([0.35, 0.45, 0.20], np.float32)).sum(-1, keepdims=True)
    ratio = np.log(np.clip(grey ** (1 - own) * ratio ** own, 0.1, 6.0))
    # Rock holds less contrast than woods with their black gaps; snow's edges on rock need all of it.
    patchy = smooth(0.02, 0.25, blurred(snow, 12.0))
    most = (1.15 - 0.62 * rock * (1 - patchy))[..., None]
    ratio = np.exp(most * np.tanh(ratio / most))

    # ---- walls: seen from above they are a smear in every photograph; the lidar has their ledges and ribs, the breaks are drawn
    steep = np.hypot(gx, gz)
    wall = smooth(0.65, 1.15, steep) * (1.0 - 0.75 * snow) * (1.0 - 0.7 * wood) * (1 - water)
    if wall.max() > 0.1:
        h = relief.sample(x, z)
        # The game's own sun here: it is these faces' light that the mesh is too coarse to draw.
        here = SUN.astype(np.float32)
        shine = lambda fx, fz: np.log(light(here, 1.0, sky, fx, fz, 0.14))
        smoothed, empty = shine(gx, gz), lambda: np.empty(h.shape, np.float32)
        tilt = (0.17 + 0.20 * smooth(0.8, 1.7, steep)).astype(np.float32)
        X, Z = (v.astype(np.float32) for v in np.meshgrid(x, z))
        broken, joints = 0.0, 0.0
        for salt, (size, high, share, crack) in enumerate(((70.0, 0.8, 0.46, 0.45), (36.0, 0.5, 0.58, 0.60), (19.0, 1.1, 0.72, 0.65), (11.0, 0.9, 0.72, 0.35))):
            if size < 2.4 * step:
                continue
            fz, fx = np.gradient(blurred(h, max(0.30 * size, 0.55 * step)), step)
            joint = empty()
            # The blocks lean a little with the gneiss's own layers.
            a, b = facets(X, (h + 0.22 * X - 0.12 * Z).astype(np.float32), Z, np.ascontiguousarray(fx).astype(np.float32), np.ascontiguousarray(fz).astype(np.float32),
                          size, high, tilt, 11 * salt, empty(), empty(), joint)
            broken = broken + share * (shine(a, b) - smoothed)
            joints = joints + crack * joint
        fine = 0.95 * np.tanh(broken / 0.95) - 0.8 * np.tanh(joints / 0.8)
        # The land's own gullies and ribs, as the lidar has them: they run down the walls and are what the eye follows from afar.
        hollow = 0.30 * np.clip((h - blurred(h, 6.0)) / (0.8 + 1.1 * steep), -1.4, 0.7) + 0.16 * np.clip((h - blurred(h, 20.0)) / (3.0 + 3.2 * steep), -1.4, 0.8)
        # The gneiss's banding: long level bands a dozen to thirty metres high, dipping a little, a shade darker and lighter.
        band = strata(X, (h + 0.22 * X - 0.12 * Z).astype(np.float32), Z, empty())
        # A picture from above shows a wall as upright streaks: the steeper, the less of it.
        level = np.log(ratio) * (1.0 - 0.72 * wall * smooth(0.8, 1.8, steep))[..., None]
        drawn = ((fine + hollow) * wall + 0.13 * band * wall * rock).astype(np.float32)
        # On the steepest walls a texel is two or three times as tall as wide: evened out along the level lines, or every one would show as an upright dash.
        drawn = np.exp(along_contours(drawn, gx, gz, 0.9 * smooth(1.2, 2.2, steep).astype(np.float32), 1.15, empty()))
        drawn /= blurred(drawn, 40.0)                       # the rock's own brightness stays the satellite's
        ratio = np.exp(level) * drawn[..., None]
    out = out * np.where(known[..., None], ratio, 1.0)

    # ---- woods: from the valley the crowns hide the ground between them that a picture from above shows
    evenlum = even @ np.array([0.35, 0.45, 0.20], np.float32)
    tree = smooth(0.062, 0.036, evenlum) * smooth(0.02, 0.12, blurred(green, 9.0)) * known * (1 - water)
    cover = blurred(tree, 15.0)
    crowns = np.stack([blurred(out[..., k] * tree, 15.0) for k in range(3)], -1) / np.maximum(cover, 1e-3)[..., None]
    hide = (1.0 - (1.0 - np.clip(cover, 0, 1)) ** 2.4) * (1.0 - tree) * smooth(0.04, 0.16, cover) * 0.85
    out = out + hide[..., None] * (crowns * 1.12 - out)
    # Stands of other ages and kinds: beside a photograph the satellite's 10 m pixels made the woods too even between 10 and 80 m.
    bright = out @ np.array([0.35, 0.45, 0.20], np.float32)
    stands = np.clip(np.log(blurred(bright, 7.0) / blurred(bright, 55.0)), -0.6, 0.6)
    out = out * np.exp(1.35 * stands * smooth(0.5, 0.9, wood))[..., None]
    return np.clip(out, 0.003, 0.88)


# ---- the woods from the side ---------------------------------------------------------------------------------------------
# A picture from above shows a tree on a slope as a round blot beside its shadow, and seen flat from the valley the blot is a level dash. There a tree stands upright: it hides the slope behind it as far
# up as it is tall, stands dark before a meadow, and a wood is one tree before the next with only their lit tips to be seen. Every texel therefore takes the colour of what a sight from the circuit's middle
# meets on its way to it. The road lies within a kilometre of there and the slopes five to fourteen off: from everywhere on it the trees stand upright.

@nb.njit(fastmath=True)
def chance(i, j, k):
    v = (i * 374761393 + j * 668265263 + k * 1274126177) & 0xFFFFFFFF
    v = ((v ^ (v >> 13)) * 1103515245) & 0xFFFFFFFF
    return ((v ^ (v >> 16)) & 0xFFFF) / 65536.0


@nb.njit(parallel=True, fastmath=True)
def plant(tree, lum, h, cell, oi, oj, rows, cols, tall):
    """One tree a square of cell x cell texels where the picture has one, at its darkest texel. rows, cols: its place in texels; tall: its height in metres, 0 for none. oi, oj: the block's first square."""
    for i in nb.prange(rows.shape[0]):
        for j in range(rows.shape[1]):
            best, r, c, most = 1e9, 0, 0, 0.0
            for a in range(cell):
                for b in range(cell):
                    p, q = i * cell + a, j * cell + b
                    most = max(most, tree[p, q])
                    v = lum[p, q] + 0.012 * chance(p + oi * cell, q + oj * cell, 5)
                    if v < best:
                        best, r, c = v, p, q
            rows[i, j], cols[i, j] = r + 0.6 * (chance(i + oi, j + oj, 1) - 0.5), c + 0.6 * (chance(i + oi, j + oj, 2) - 0.5)
            low = 1.0 - 0.45 * min(max((h[r, c] - 900.0) / 350.0, 0.0), 1.0)           # shorter towards the timber line
            tall[i, j] = (10.0 + 13.0 * chance(i + oi, j + oj, 3)) * low if most > 0.35 + 0.3 * chance(i + oi, j + oj, 4) else 0.0


@nb.njit(parallel=True, fastmath=True)
def stand(colour, crown, h, tree, cell, oi, oj, rows, cols, tall, x0, z0, step, hidden, sun_x, sun_z, out, share):
    """colour: the picture; crown: the colour its trees have thereabouts. out: what the sight to each texel meets; share: how much of that is trees."""
    n, m = h.shape
    for i in nb.prange(n):
        for j in range(m):
            for k in range(3):
                out[i, j, k] = colour[i, j, k]
            share[i, j] = tree[i, j]
            x, z = x0 + (j + 0.5) * step, z0 + (i + 0.5) * step
            if max(abs(x), abs(z)) < hidden:
                continue
            r = math.sqrt(x * x + z * z)
            dx, dz, y = -x / r, -z / r, h[i, j]
            rise, side = (y - 5.0) / r, -dz * sun_x + dx * sun_z
            left, a0, a1, a2 = 1.0, 0.0, 0.0, 0.0
            for s in range(36, -1, -1):                                               # from the eye's side towards the texel
                pi, pj = i + dz * s, j + dx * s
                if pi < 1 or pj < 1 or pi >= n - 2 or pj >= m - 2:
                    continue
                if y - rise * s * step - h[int(pi), int(pj)] > 23.5:                  # higher over the ground than the tallest tree
                    continue
                for o in (0, 1, -1):
                    ci, cj = int((pi + dx * o * cell) / cell), int((pj - dz * o * cell) / cell)
                    if ci < 0 or cj < 0 or ci >= tall.shape[0] or cj >= tall.shape[1] or tall[ci, cj] <= 0:
                        continue
                    ti, tj = rows[ci, cj] - i, cols[ci, cj] - j
                    a = tj * dx + ti * dz
                    if a < -0.6 or abs(a - s) > 0.5 * cell:
                        continue
                    p, t = int(rows[ci, cj] + 0.5), int(cols[ci, cj] + 0.5)
                    lat, q = (-tj * dz + ti * dx) * step, (y - rise * a * step - h[p, t]) / tall[ci, cj]
                    if q >= 1.0:
                        continue
                    q = max(q, 0.0)
                    w = (0.6 + 0.115 * tall[ci, cj]) * (1.0 - q) ** 0.85 + 0.25       # half the crown's width at that height
                    cover = min(max((w + 0.5 * step - abs(lat)) / step, 0.0), min(1.0, 2.0 * w / step))
                    if cover <= 0.02:
                        continue
                    # Each tree has a tone of its own, a lit tip, a dark foot, and the sun on one side.
                    f = left * cover * (0.70 + 0.65 * chance(ci + oi, cj + oj, 6)) * (0.42 + 1.25 * q) * (1.0 + 0.32 * min(max(lat * side / w, -1.0), 1.0))
                    a0 += f * crown[p, t, 0]
                    a1 += f * crown[p, t, 1]
                    a2 += f * crown[p, t, 2]
                    left *= 1.0 - cover
                if left < 0.06:
                    break
            if left < 0.995:
                # The ground between lies in their shade; where the picture has a crown from above there is only that shade.
                g = left * (1.0 - 0.45 * (1.0 - left) - 0.35 * tree[i, j])
                out[i, j, 0], out[i, j, 1], out[i, j, 2] = a0 + g * colour[i, j, 0], a1 + g * colour[i, j, 1], a2 + g * colour[i, j, 2]
                share[i, j] = 1.0 - left * (1.0 - tree[i, j])


def upright(rgb, x, z, origin):
    """rgb: a linear picture at the texels x by z with its woods stood up. Their mean light over a hundred metres stays what the satellite measured. origin: the block's first row and column."""
    step = float(x[1] - x[0])
    blurred = lambda a, metres: ndimage.gaussian_filter(a, metres / step)
    luma = np.array([0.2126, 0.7152, 0.0722], np.float32)
    lum, h, water = rgb @ luma, cells("prep_h", x, z, 3), cells("class", x, z)[..., 3] / 255.0
    green = (rgb[..., 1] - 0.5 * (rgb[..., 0] + rgb[..., 2])) / np.maximum(rgb[..., 1], 1e-3)
    tree = (smooth(0.060, 0.036, lum) * smooth(0.10, 0.20, green) * (1 - water)).astype(np.float32)
    near = blurred(tree, 25.0) + 1e-3
    crown = np.stack([blurred(rgb[..., k] * tree, 25.0) / near for k in range(3)], -1).astype(np.float32)
    cell = max(int(round(6.0 / step)), 1)
    size = (rgb.shape[0] // cell, rgb.shape[1] // cell)
    rows, cols, tall = (np.zeros(size, np.float32) for _ in range(3))
    first = (origin[0] // cell, origin[1] // cell)
    plant(tree, lum, h, cell, *first, rows, cols, tall)
    out, share, flat = np.empty_like(rgb), np.empty_like(tree), math.hypot(SUN[0], SUN[2])
    stand(rgb, crown, h, tree, cell, *first, rows, cols, tall, float(x[0] - step / 2), float(z[0] - step / 2), step, GROUND_HALF, float(SUN[0] / flat), float(SUN[2] / flat), out, share)
    same = np.clip((blurred(lum, 45.0) + 1e-3) / (blurred(out @ luma, 45.0) + 1e-3), 0.6, 2.2)
    return out * (1 + (same - 1) * smooth(0.0, 0.25, blurred(share, 20.0)))[..., None]


def from_the_valley(which):
    """work/flat_<which>.npy with its woods stood up, as Import/World/Range/range_<which>.png."""
    t0 = time.time()
    flat = np.load(os.path.join(WORK, f"flat_{which}.npy"), mmap_mode="r")
    size, block, margin = flat.shape[0], 1024, 96
    x0, z0, step = (NEAR[0], NEAR[2], (NEAR[1] - NEAR[0]) / size) if which == "near" else (-SQUARE, -SQUARE, 2 * SQUARE / size)
    picture, table = np.array(flat), to_linear(np.arange(256) / 255.0).astype(np.float32)
    for r in range(0, size, block):
        for c in range(0, size, block):
            r0, r1, c0, c1 = max(r - margin, 0), min(r + block + margin, size), max(c - margin, 0), min(c + block + margin, size)
            x, z = x0 + (np.arange(c0, c1) + 0.5) * step, z0 + (np.arange(r0, r1) + 0.5) * step
            if max(abs(x).max(), abs(z).max()) < GROUND_HALF:
                continue
            rgb = upright(table[flat[r0:r1, c0:c1]], x, z, (r0, c0))[r - r0:r - r0 + block, c - c0:c - c0 + block]
            picture[r:r + block, c:c + block] = (to_srgb(rgb) * 255.0 + 0.5).astype(np.uint8)
    path = os.path.join(OUT, f"range_{which}.png")
    os.makedirs(OUT, exist_ok=True)
    Image.fromarray(picture).save(path, compress_level=4)
    print(f"range_{which}.png: {os.path.getsize(path) / 1e6:.0f} MB, its woods stood up in {time.time() - t0:.0f} s", flush=True)


def texture(which):
    """which: near or far, or near:x0,x1,z0,z1 to paint only the blocks touching that part again."""
    t0 = time.time()
    size = 8192
    which, _, part = which.partition(":")
    part = [float(v) for v in part.split(",")] if part else None
    if which == "near":
        x0, z0, step = NEAR[0], NEAR[2], (NEAR[1] - NEAR[0]) / size
    else:
        x0, z0, step = -SQUARE, -SQUARE, 2 * SQUARE / size
    aerial, relief = Aerial("near" if which == "near" else "far"), Relief()
    rim = Rim()
    path = os.path.join(WORK, f"flat_{which}.npy")
    picture = np.load(path) if part else np.zeros((size, size, 3), np.uint8)
    block, margin = 1024, 40
    for r in range(0, size, block):
        for c in range(0, size, block):
            z = z0 + (np.arange(r - margin, r + block + margin) + 0.5) * step
            x = x0 + (np.arange(c - margin, c + block + margin) + 0.5) * step
            if part and (x[-1] < part[0] or x[0] > part[1] or z[-1] < part[2] or z[0] > part[3]):
                continue
            # Under the game's own ground nothing is seen, but its colour has to be there: seen flat across the rim, small mip levels reach far inwards.
            hidden = max(abs(x).max(), abs(z).max()) < GROUND_HALF
            rgb = np.zeros((len(z), len(x), 3), np.float32) if hidden else paint(x, z, aerial, relief)
            rgb = rim.join(rgb, x, z)
            picture[r:r + block, c:c + block] = (to_srgb(rgb[margin:-margin, margin:-margin]) * 255.0 + 0.5).astype(np.uint8)
        print(f"  {which}: rows {r + block}/{size}, {time.time() - t0:.0f} s", flush=True)
    np.save(path, picture)
    from_the_valley(which)


def horizon():
    """The land beyond the square, 4096 texels of 32 m over +-65536 m: the satellite's four tiles of the same pass, the light taken out by the coarse slopes."""
    t0 = time.time()
    size, reach = 4096, 65536.0
    centres = (np.arange(size) + 0.5) * 2 * reach / size - reach
    e, n = map_coords(centres, centres, 32612)
    folder, index = folder_index("s2_20220721")
    band = {}
    for b in ("B04", "B03", "B02", "B08", "B11"):
        out, known = np.zeros((size, size), np.float32), np.zeros((size, size), bool)
        for tile in ("WP", "VP", "WN", "VN"):
            m, a = index[f"{b}_far_{tile}"], np.load(os.path.join(folder, f"{b}_far_{tile}.npy")).astype(np.float32)
            r, c = ((m["y0"] - n) / m["dy"] - 0.5).astype(np.float32), ((e - m["x0"]) / m["dx"] - 0.5).astype(np.float32)
            t = np.empty(out.shape, np.float32)
            inside = (r > 0) & (c > 0) & (r < a.shape[0] - 1) & (c < a.shape[1] - 1) & ~known
            bilinear((a > 0).astype(np.float32), r, c, t)
            inside &= t > 0.99
            bilinear(a, r, c, t)
            out[inside] = t[inside] / 10000.0
            known |= inside
        # What no tile covers takes its nearest neighbour's.
        if not known.all():
            out = out[tuple(ndimage.distance_transform_edt(~known, return_distances=False, return_indices=True))]
        band[b] = out
    f = np.load(os.path.join(WORK, "far.npz"))
    where = ((centres + reach) / 128.0).astype(np.float32)
    R, C = np.repeat(where[:, None], size, 1), np.repeat(where[None], size, 0)
    h = bilinear(f["height"], R, C, np.empty((size, size), np.float32)) + (centres[None] ** 2 + centres[:, None] ** 2).astype(np.float32) / (2 * EARTH)
    ndsi = (band["B03"] - band["B11"]) / (band["B03"] + band["B11"] + 1e-3)
    ndvi = (band["B08"] - band["B04"]) / (band["B08"] + band["B04"] + 1e-3)
    visible = (band["B04"] + band["B03"] + band["B02"]) / 3
    snow = smooth(0.18, 0.42, ndsi) * smooth(0.22, 0.40, visible) * (h > 250)
    # Bright and cold in the short infrared below the peaks is a cloud, not snow: it takes the colour round about.
    cloud = ndimage.binary_dilation((visible > 0.26) & (h < 900) & (snow < 0.5), iterations=4)
    rgb = np.stack([band["B04"], band["B03"], band["B02"]], -1)
    if cloud.any():
        rgb = rgb[tuple(ndimage.distance_transform_edt(cloud, return_distances=False, return_indices=True))]
    gz, gx = np.gradient(h, 2 * reach / size)
    plants = smooth(0.25, 0.55, ndvi)
    wood = smooth(0.45, 0.62, ndvi) * smooth(0.075, 0.050, band["B03"]) * smooth(0.27, 0.20, band["B11"])
    left = light_left(np.log(light(scene_sun(), 1.0, 1.0, gx, gz)).astype(np.float32), plants, wood * (1 - snow), np.hypot(gx, gz), 2 * reach / size)
    rgb = (rgb * np.exp(-0.55 * np.tanh(left / 0.55))[..., None]).astype(np.float32)
    rgb, _, _ = colours(rgb, snow, plants, h, gx, gz, ndvi, np.zeros_like(h), wood)
    Image.fromarray((to_srgb(np.clip(rgb, 0.004, 0.86)) * 255 + 0.5).astype(np.uint8)).save(os.path.join(OUT, "range_horizon.png"), compress_level=4)
    print(f"range_horizon.png: {100 * cloud.mean():.2f} % cloud mended, {time.time() - t0:.0f} s")


class Rim:
    """The game's own ground from afar, carried on past its edge as in a mirror while it turns into the real land."""

    def __init__(self):
        a = np.asarray(Image.open(os.path.join(WORLD, "Ground", "plan_outer.png")).convert("RGB")).astype(np.float32) / 255.0
        self.a = to_linear(a).astype(np.float32)

    def join(self, rgb, x, z):
        X, Z = np.meshgrid(x, z)
        d = np.hypot(np.maximum(np.abs(X) - GROUND_HALF, 0), np.maximum(np.abs(Z) - GROUND_HALF, 0))
        if d.min() > 900:
            return rgb
        mirror = lambda v: np.where(np.abs(v) > GROUND_HALF, np.sign(v) * (2 * GROUND_HALF - np.abs(v)), v)
        s = 2 * GROUND_HALF / self.a.shape[0]
        R, C = ((mirror(Z) + GROUND_HALF) / s - 0.5).astype(np.float32), ((mirror(X) + GROUND_HALF) / s - 0.5).astype(np.float32)
        own = np.stack([bilinear(np.ascontiguousarray(self.a[..., k]), R, C, np.empty(R.shape, np.float32)) for k in range(3)], -1)
        w = smooth(0.0, 900.0, d)[..., None]
        return own * (1 - w) + rgb * w


if __name__ == "__main__":
    for what in sys.argv[1:]:
        {"base": base, "horizon": horizon, "trees": lambda: [from_the_valley(w) for w in ("near", "far")]}.get(what, lambda: texture(what))()
