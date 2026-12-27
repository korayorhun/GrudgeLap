"""The shoulder's ground: crushed red volcanic cinder, loose and packed, and the soil it peters out in, as tiles of 4 x 4 m.
Usage: python road_gravel.py [layer ...]        (0 to 3; without any, all of them)
Writes into Import/World/Road, 4096 x 4096 each, and 2048 x 2048 as <name>_2k.png:
  T_Road_Stones<k>_Color.png     (sRGB) absolute albedo; A the height, LOW to HIGH millimetres about the ground's mean: the engine raises the strip by it (road_shaders.py RELIEF_HLSL)
  T_Road_Stones<k>_Surface.png   (linear) R, G the normal's lean along the picture's columns and rows, 0.5 +- 0.5: slope / sqrt(1 + slope^2); B the stone's lot (the soil: roughness, which nobody reads);
                                 A the share of the sky that reaches the point
A stone's lot is a number from 0 to 1, the same over the whole stone and evenly spread over all of them: road_shaders.py Weathered takes the paint off those whose lot lies below the share of bare
stones at that place.
Layers: 0 loose cinder, coarse, 1 loose cinder of the finer sieve, half silted up, 2 cinder packed by tyres into its own dust, 3 soil, straw and the last stray stones.

The stones are solid ones, dropped one after the other (road_bed.py). Until 0.97 they were cuttings of a scan (Poly Haven rocky_gravel) with a new tone on each: nine tenths of its height lie within three
millimetres, so the shoulder was a print of stones, and seen flat a print is level dashes. The earth between the packed stones and the soil are still quilted from scans."""
import os
import sys
import time

from scipy import ndimage as ndi

import road_bed
from road_lib import *

N, SIZE = 4096, 4.0
PX = SIZE / N                                  # metres a pixel
LOW, HIGH = -20.0, 24.0                        # millimetres
WRAP = ("wrap", "wrap")
CINDER = [  # share, linear albedo: a cinder pit's stones as photographs show them, each with its own tint; the paint's orange is the most of them, every tenth is grey or pale
    (0.27, (0.266, 0.082, 0.019)),     # orange rust
    (0.21, (0.207, 0.072, 0.020)),     # burnt orange
    (0.13, (0.132, 0.046, 0.019)),     # red brown
    (0.10, (0.102, 0.056, 0.027)),     # brown
    (0.08, (0.255, 0.130, 0.042)),     # ochre
    (0.05, (0.076, 0.030, 0.018)),     # wine
    (0.06, (0.029, 0.023, 0.019)),     # near black
    (0.065, (0.128, 0.108, 0.080)),    # grey
    (0.035, (0.290, 0.225, 0.150)),    # pale
]
FINES = (0.150, 0.060, 0.021)                  # what the stones lie in: their own dust


class Scan:
    """One Poly Haven set: linear albedo, height in millimetres over the ground round it, slopes, roughness, occlusion."""
    def __init__(self, folder, name, tile, side=4096, leaves=False):
        find = {k: next(f for f in os.listdir(folder) if f"_{k}_" in f) for k in ("diff", "disp", "nor_gl", "rough", "ao")}
        from PIL import Image

        def grey(kind):
            with Image.open(os.path.join(folder, find[kind])) as im:
                return np.asarray(im.convert("L").resize((side, side), Image.LANCZOS), np.float32) / 255.0

        with Image.open(os.path.join(folder, find["diff"])) as im:
            self.rgb = to_linear(np.asarray(im.convert("RGB").resize((side, side), Image.LANCZOS)))
        with Image.open(os.path.join(folder, find["nor_gl"])) as im:
            n = np.asarray(im.convert("RGB").resize((side, side), Image.LANCZOS), np.float32) / 127.5 - 1.0
        z = np.maximum(n[..., 2], 0.22)
        self.sx, self.sy = -n[..., 0] / z, n[..., 1] / z
        del n, z
        self.sx -= self.sx.mean()
        self.sy -= self.sy.mean()
        path = os.path.join(folder, find["disp"])
        h = read_grey16(path, side) if path.endswith(".png") else grey("disp")
        step = tile / side * 1000.0                                                      # mm a pixel
        soft = blur(h, 2.0, WRAP)
        rise = (np.roll(soft, -1, 1) - np.roll(soft, 1, 1)) / (2 * step)
        same = blur(self.sx, 2.0, WRAP)
        self.mm = float((rise * same).sum() / (rise * rise).sum())                        # the height's range, from the slopes the normal map shows
        h = h * self.mm
        h = h - blur(h, 0.16 / tile * side, WRAP)
        spread = float(h.std())
        self.h = np.clip(h, -4.5 * spread, 4.5 * spread)                                  # what sticks out higher is a leaf's tip
        self.rough, self.ao = grey("rough"), grey("ao")
        self.tile, self.side = tile, side
        print(f"  {name}: height range {self.mm:.0f} mm, deviation {self.h.std():.1f} mm, slopes {self.sx.std():.2f}, albedo {self.rgb.mean((0, 1)).round(3)}")
        if leaves:
            self.cover_leaves()

    def layers(self):
        return [self.rgb[..., 0], self.rgb[..., 1], self.rgb[..., 2], self.sx, self.sy, self.rough, self.ao]

    def cover_leaves(self):
        """Pale, yellow, green and pink slivers are the gum tree's: stones from clean places are laid over them."""
        r, g, b = (self.rgb[..., i] for i in range(3))
        lum = luminance(self.rgb)
        odd = (g > 0.74 * r) & (b < 0.55 * g) & (lum > 0.07)                                # yellow and green
        odd |= (b > 0.55 * g) & (r > 1.9 * g) & (r > 0.10)                                  # pink and wine red
        odd |= lum > 0.34                                                                  # white: quartz and dry leaves
        odd = ndi.binary_opening(odd, iterations=1)
        mask = np.clip(blur(ndi.binary_dilation(odd, iterations=6).astype(np.float32), 2.0, WRAP) * 1.6, 0, 1)
        print(f"  leaves and quartz on {100 * mask.mean():.1f} % of it")
        for oy, ox in ((0.31, 0.17), (0.58, 0.43), (0.13, 0.71), (0.77, 0.29)):
            shift = (int(oy * self.side), int(ox * self.side))
            put = mask * (1.0 - np.roll(mask, shift, (0, 1)))
            for i in range(3):
                self.rgb[..., i] = lerp(self.rgb[..., i], np.roll(self.rgb[..., i], shift, (0, 1)), put)
            for name in ("h", "sx", "sy", "rough", "ao"):
                a = getattr(self, name)
                setattr(self, name, lerp(a, np.roll(a, shift, (0, 1)), put))
            mask = mask - put


def quilt(rng, scans, grid=6, scale=(1.0, 1.8), tones=0.07):
    """A tile of cuttings, each pixel from the one that lies nearest and highest. scans: (scan, share, height gain).
    Returns albedo, height mm, slopes, roughness, occlusion."""
    best = np.full((N, N), -1e6, np.float32)
    height = np.zeros((N, N), np.float32)
    out = [np.zeros((N, N), np.float32) for _ in range(7)]
    share = np.array([s[1] for s in scans], np.float64)
    pitch = N / grid
    places = [(i, j) for i in range(grid) for j in range(grid)]
    rng.shuffle(places)
    for i, j in places:
        scan, _, lift = scans[int(rng.choice(len(scans), p=share / share.sum()))]
        cy, cx = (i + 0.5 + rng.uniform(-0.32, 0.32)) * pitch, (j + 0.5 + rng.uniform(-0.32, 0.32)) * pitch
        reach = int(pitch * 1.25)
        size = float(np.exp(rng.uniform(math.log(scale[0]), math.log(scale[1]))))
        angle, flip = rng.uniform(0, 2 * math.pi), float(rng.choice((-1, 1)))
        c, s = math.cos(angle), math.sin(angle)
        ys, xs = np.arange(int(cy) - reach, int(cy) + reach), np.arange(int(cx) - reach, int(cx) + reach)
        dy, dx = (ys[:, None] - cy).astype(np.float32), (xs[None, :] - cx).astype(np.float32)
        near = np.sqrt(dy * dy + dx * dx) / pitch + 0.16 * fbm(rng, (len(ys), len(xs)), 0.30 / PX, 4, 0.55)
        # the tile's pixel -> the scan's: turned, mirrored, enlarged
        k = PX / size / scan.tile * scan.side
        u = (c * dx + s * dy) * k * flip + rng.uniform(0, scan.side)
        w = (-s * dx + c * dy) * k + rng.uniform(0, scan.side)
        take = (ys % N)[:, None], (xs % N)[None, :]
        coords = np.stack([w, u])
        h = ndi.map_coordinates(scan.h, coords, order=1, mode="grid-wrap") * size * lift
        value = h - 46.0 * near
        won = value > best[take]
        best[take] = np.where(won, value, best[take])
        height[take] = np.where(won, h, height[take])
        tone = np.exp(rng.normal(0, tones)) * np.exp(rng.normal(0, tones * 0.35, 3))
        cut = [ndi.map_coordinates(a, coords, order=1, mode="grid-wrap") for a in scan.layers()]
        gu, gw = cut[3] * flip * lift, cut[4] * lift
        cut[3], cut[4] = c * gu - s * gw, s * gu + c * gw
        for n in range(7):
            a = cut[n] * np.float32(tone[n]) if n < 3 else cut[n]
            out[n][take] = np.where(won, a, out[n][take])
    if best.min() < -1e5:
        raise RuntimeError("the cuttings leave a hole")
    return np.dstack(out[:3]), height, out[3], out[4], out[5], out[6]


def straw(rng, rgb, height, sx, sy, count, colours, length=(0.02, 0.14)):
    """Dead stems lying about: thin, bent, pale, with their shadow side."""
    for _ in range(count):
        n = int(rng.uniform(*length) / PX * (0.5 + rng.random()))
        if n < 8:
            continue
        angle = rng.uniform(0, 2 * math.pi) + np.cumsum(rng.normal(0, 0.012, n)) + rng.normal(0, 0.9) * np.linspace(0, 1, n) ** 2
        y, x = rng.uniform(0, N) + np.cumsum(np.sin(angle)), rng.uniform(0, N) + np.cumsum(np.cos(angle))
        wide = rng.uniform(0.5, 1.5)
        tone = colours[int(rng.integers(len(colours)))] * rng.uniform(0.7, 1.15)
        nx, ny = -np.sin(angle), np.cos(angle)
        lift = 1.0 + 0.6 * np.sin(np.linspace(0, math.pi, n))
        for off in np.arange(-wide - 1.5, wide + 1.51, 0.5):
            iy, ix = np.rint(y + ny * off).astype(int) % N, np.rint(x + nx * off).astype(int) % N
            if abs(off) <= wide:
                cover = 0.92 * min(1.0, wide + 0.5 - abs(off))
                rgb[iy, ix] = rgb[iy, ix] * (1 - cover) + tone * (0.80 + 0.20 * math.cos(off / wide * 1.4)) * cover
                height[iy, ix] = np.maximum(height[iy, ix], 3.0 * lift)
                sx[iy, ix], sy[iy, ix] = 0.7 * nx * -off / wide, 0.7 * ny * -off / wide
            else:
                rgb[iy, ix] *= 0.86


def skin():
    """How light the skin of a rock is from place to place, over its mean, 0.25 x 0.25 m at the tile's step (road_stones.py makes it)."""
    grain = luminance(to_linear(read_rgb(os.path.join(OUT, "T_Road_Rock_Color.png"))))
    grain = halve(halve(grain)) if grain.shape[0] == 1024 else grain
    return grain / grain.mean()


def tinted(rng, bed, fines):
    """Every stone in a tone of the cinder's palette, with the grain of a rock's skin; fines: the colour of what lies between them, a map. Returns albedo and the stones' lots."""
    count = len(bed.size)
    chance = np.array([k[0] for k in CINDER], np.float64)
    tone = np.array([k[1] for k in CINDER], np.float32)[rng.choice(len(CINDER), count, p=chance / chance.sum())]
    tone = tone * np.exp(rng.normal(0, 0.22, (count, 1)) + rng.normal(0, 0.05, (count, 3))).astype(np.float32)
    lot = rng.permutation(count).astype(np.float32) / max(count - 1, 1)
    grain, stone = skin(), bed.stone
    side = grain.shape[0]
    # each stone reads another piece of the skin
    shift = rng.integers(0, side, (count + 1, 2))
    y, x = np.arange(N)[:, None] + shift[stone, 0], np.arange(N)[None, :] + shift[stone, 1]
    own = np.clip(grain[y % side, x % side], 0.45, 1.8)
    rgb = np.where((stone >= 0)[..., None], tone[stone] * own[..., None], fines)
    return rgb.astype(np.float32), np.where(stone >= 0, lot[stone], 0.5 + 0.0 * own).astype(np.float32)


def slopes(height):
    """The height's fall along the picture's columns and rows, height in millimetres."""
    step = 2000.0 * PX
    return (np.roll(height, -1, 1) - np.roll(height, 1, 1)) / step, (np.roll(height, -1, 0) - np.roll(height, 1, 0)) / step


def finish(k, rgb, height, lot, mean, pale=0.34, shade=0.35):
    """Tones to the wanted mean, a little of the sky's share into them (where a pixel holds many stones nothing else tells of the gaps between them), and out to disk. height: mm."""
    lum = luminance(rgb)
    rgb = rgb * (np.where(lum > pale, pale + (lum - pale) * 0.35, lum) / np.maximum(lum, 1e-4))[..., None]
    open_ = road_bed.sky((height * 0.001).astype(np.float32), PX)
    rgb = np.maximum(rgb, 0.0) * lerp(1.0, open_ / open_.mean(), shade)[..., None]
    rgb *= np.array(mean, np.float32) / rgb.mean((0, 1))
    sx, sy = slopes(height)
    long = np.sqrt(1.0 + sx * sx + sy * sy)
    colour = np.dstack([rgb, np.clip((height - LOW) / (HIGH - LOW), 0, 1)])
    surface = np.clip(np.dstack([0.5 + 0.5 * sx / long, 0.5 + 0.5 * sy / long, lot, open_]), 0, 1)
    for suffix, a, b in (("", colour, surface), ("_2k", halve(colour), halve(surface))):          # the smaller ones are what the game loads
        save(os.path.join(OUT, f"T_Road_Stones{k}_Color{suffix}.png"), np.dstack([to_srgb8(a[..., :3], np.random.default_rng(k)), np.rint(a[..., 3] * 255).astype(np.uint8)]))
        save(os.path.join(OUT, f"T_Road_Stones{k}_Surface{suffix}.png"), np.rint(b * 255).astype(np.uint8))
    print(f"  layer {k}: albedo {rgb.mean((0, 1)).round(3)}, height {np.percentile(height[::8, ::8], (0, 1, 5, 25, 50, 75, 95, 99, 100)).round(1)} mm, deviation {height.std():.1f}, sky {open_.mean():.2f}")


def sand(rng, coarse=0.004):
    """Grit too small to be stones: a rough skin of millimetres, deviation 1."""
    return fbm(rng, (N, N), coarse / PX, 2, 0.7, (True, True))


def main():
    started = time.time()
    wanted = [int(a) for a in sys.argv[1:]] or [0, 1, 2, 3]

    def dust(rng, tone=FINES):
        """The fines' own colour: their stones' dust, lighter and darker by the hand's breadth, speckled by its grains."""
        light = np.exp(0.16 * fbm(rng, (N, N), 0.12 / PX, 3, 0.5, (True, True)) + 0.22 * sand(rng, 0.0045))
        return np.array(tone, np.float32) * light[..., None]

    if 0 in wanted:
        rng = np.random.default_rng(980)
        bed = road_bed.Bed(rng, N, SIZE)
        for _ in range(6):
            bed.tip(2250, 0.007, 0.040, 2.6)
        bed.tip(700, 0.014, 0.060, 2.4, tries=10, sink=0.26, over=0.013)                     # the larger ones lie on top: the small run down between them
        bed.tip(1500, 0.006, 0.015, 2.5, tries=14, over=0.004)
        patches = fbm(rng, (N, N), 0.30 / PX, 3, 0.6, (True, True))
        share = bed.silt(np.quantile(bed.height, 0.13) + 0.0030 * patches + 0.0006 * sand(rng))
        bed.tip(5000, 0.003, 0.008, 2.5, tries=3, sink=0.3, over=0.020)                       # grit on the fines
        rgb, lot = tinted(rng, bed, dust(rng))
        h = (bed.height - bed.height.mean()) * 1000.0
        finish(0, rgb, h, lot, (0.168, 0.066, 0.024))
        print(f"  {share:.2f} of it fines, {time.time() - started:.0f} s", flush=True)
    if 1 in wanted:
        rng = np.random.default_rng(981)
        bed = road_bed.Bed(rng, N, SIZE, seed=99)
        for _ in range(5):
            bed.tip(5200, 0.005, 0.024, 2.7, over=0.009)
        bed.tip(420, 0.012, 0.042, 2.4, tries=10, sink=0.30, over=0.010)
        bed.tip(5000, 0.0045, 0.010, 2.5, tries=14, over=0.003)
        patches = fbm(rng, (N, N), 0.22 / PX, 3, 0.6, (True, True))
        share = bed.silt(np.quantile(bed.height, 0.26) + 0.0022 * patches + 0.0006 * sand(rng))
        bed.tip(9000, 0.003, 0.008, 2.5, tries=3, sink=0.3, over=0.020)
        rgb, lot = tinted(rng, bed, dust(rng))
        h = (bed.height - bed.height.mean()) * 1000.0
        finish(1, rgb, h, lot, (0.158, 0.063, 0.024))
        print(f"  {share:.2f} of it fines, {time.time() - started:.0f} s", flush=True)
    if 2 in wanted:
        # Tyres have pressed the stones into their own dust: tops worn level, a pavement with the larger ones standing out of it by a few millimetres.
        rng = np.random.default_rng(982)
        bed = road_bed.Bed(rng, N, SIZE, seed=100)
        for _ in range(3):
            bed.tip(3600, 0.006, 0.030, 2.5, over=0.006)
        bed.tip(500, 0.012, 0.045, 2.3, tries=10, sink=0.34, over=0.006)
        patches = fbm(rng, (N, N), 0.24 / PX, 3, 0.6, (True, True))
        level = np.quantile(bed.height, 0.44) + 0.0019 * patches + 0.0005 * sand(rng)
        share = bed.silt(level)
        bed.tip(9000, 0.003, 0.009, 2.4, tries=1, sink=0.42, over=0.020)
        above = np.maximum(bed.height - level, 0.0) * 1000.0
        h = (level - level.mean()) * 1000.0 * 0.5 + 9.0 * (1.0 - np.exp(-above / 9.0))
        rgb, lot = tinted(rng, bed, dust(rng, (0.165, 0.073, 0.029)))
        finish(2, rgb, h - h.mean() - 1.5, lot, (0.170, 0.073, 0.030))
        print(f"  {share:.2f} of it fines, {time.time() - started:.0f} s", flush=True)
    if 3 in wanted:
        rng = np.random.default_rng(403)
        soil = Scan(os.path.join(POLYHAVEN, "brown_mud_dry"), "brown_mud_dry", 1.3, side=2048)
        path = Scan(os.path.join(POLYHAVEN, "grass_path_3"), "grass_path_3", 1.6)
        rgb, h, sx, sy, rough, ao = quilt(rng, [(soil, 0.55, 1.0), (path, 0.45, 1.0)], 6, (1.0, 1.5), 0.05)
        rgb = rgb * (np.array((0.140, 0.104, 0.064), np.float32) / rgb.mean((0, 1)))
        h = 5.0 * np.tanh((h - np.median(h)) / 8.0)                                            # the scans' heights have cliffs where a leaf was: crumbs and clods of a few millimetres are left
        few = fbm(rng, (N, N), 0.50 / PX, 3, 0.5, (True, True))
        bed = road_bed.Bed(rng, N, SIZE, seed=101)
        bed.height = ((h + 2.5 * few) * 0.001).astype(np.float32)
        bed.tip(420, 0.006, 0.038, 2.3, tries=1, sink=0.36, over=0.030)
        # Where the gravel thins out a stone lies here and there, and in some places none.
        stray, lot = tinted(rng, bed, rgb)
        gone = (bed.stone >= 0) & (few + 0.35 * np.random.default_rng(5).standard_normal(len(bed.size) + 1).astype(np.float32)[bed.stone] < -0.15)
        h = np.where(gone, h + 2.5 * few, bed.height * 1000.0).astype(np.float32)
        rgb = np.where((bed.stone >= 0)[..., None] & ~gone[..., None], stray, rgb).astype(np.float32)
        straw(rng, rgb, h, sx, sy, 5200, [np.array(c, np.float32) for c in ((0.34, 0.265, 0.145), (0.27, 0.205, 0.110), (0.40, 0.325, 0.190), (0.20, 0.145, 0.080))])
        finish(3, rgb, h - h.mean() - 2.0, np.clip(0.90 + 0.30 * (rough - rough.mean()), 0.6, 1.0), tuple(rgb.mean((0, 1))), pale=0.45, shade=0.25)
        print(f"  {time.time() - started:.0f} s", flush=True)


if __name__ == "__main__":
    main()
