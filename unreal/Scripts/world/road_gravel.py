"""The shoulder's ground: crushed red volcanic cinder, loose and packed, and the soil it peters out in, as tiles of 4 x 4 m.
Usage: python road_gravel.py [layer ...]        (0 to 3; without any, all of them)
Writes into Import/World/Road, 4096 x 4096 each, and 2048 x 2048 as <name>_2k.png:
  T_Road_Stones<k>_Color.png     (sRGB) absolute albedo; A the stones' height, 0..1
  T_Road_Stones<k>_Surface.png   (linear) R, G the height's slope along the picture's columns and rows, 0.5 +- 0.5; B the stone's lot (the soil: roughness, which nobody reads); A occlusion
A stone's lot is a number from 0 to 1, the same over the whole stone and evenly spread over all of them: road_shaders.py Weathered takes the paint off those whose lot lies below the share of bare
stones at that place. The scans' roughness has no use: these materials have so little sheen (0.05) that it cannot be seen.
Layers: 0 and 1 loose cinder (two cuttings of their own), 2 cinder packed by tyres, with its dust, 3 soil, straw and the last stray stones.

No scan of such a road shoulder exists under a free licence, but there is one of rust-red gravel (Poly Haven rocky_gravel, 1.8 m, with a gum tree's leaves on
it) and one of red earth with gravel (red_dirt_mud_01, 1.5 m). A tile is quilted from three dozen cuttings of them, turned, mirrored and enlarged at will; where
two meet, the higher stone lies on top, so that no stone is cut through. The leaves are covered with stones from elsewhere in the scan first. Then every single
stone is found (a hill of the height map) and takes its own tone, from rust over brown to near black, as in photographs of cinder."""
import os
import sys
import time

from scipy import ndimage as ndi

from road_lib import *

N, SIZE = 4096, 4.0
PX = SIZE / N                                  # metres a pixel
WRAP = ("wrap", "wrap")
CINDER = [  # share, linear albedo: what a cinder pit's stones look like in photographs, its darker end
    (0.28, (0.210, 0.071, 0.022)),     # rust
    (0.25, (0.172, 0.066, 0.024)),     # burnt orange
    (0.17, (0.108, 0.051, 0.028)),     # brown
    (0.09, (0.112, 0.041, 0.027)),     # wine
    (0.11, (0.037, 0.028, 0.024)),     # near black
    (0.08, (0.205, 0.103, 0.040)),     # ochre
    (0.02, (0.220, 0.160, 0.105)),     # pale
]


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


def each_stone(rng, height, rgb, share=1.0, small=0.0022):
    """Gives every stone a tone of the cinder's palette on top of its own grain. A stone is a hill of the height: from every pixel the steepest way up ends on
    its top. small: metres, what is smoothed away before. share: how much of the palette is taken."""
    soft = blur(height, small / PX, WRAP)
    best, up = soft.copy(), np.arange(N * N, dtype=np.int32).reshape(N, N)
    own = up.copy()
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            if dy or dx:
                other = np.roll(soft, (dy, dx), (0, 1)) + 0.0
                higher = other > best
                best[higher] = other[higher]
                up[higher] = np.roll(own, (dy, dx), (0, 1))[higher]
    del best, own
    up = up.ravel()
    for _ in range(20):
        further = up[up]
        if np.array_equal(further, up):
            break
        up = further
    tops, stone = np.unique(up, return_inverse=True)
    del up
    count = len(tops)
    lum = luminance(rgb)
    mean = np.bincount(stone, lum.ravel(), count) / np.maximum(np.bincount(stone, minlength=count), 1)
    chance = np.array([k[0] for k in CINDER], np.float64)
    tone = np.array([k[1] for k in CINDER], np.float32)[rng.choice(len(CINDER), count, p=chance / chance.sum())]
    tone = tone * np.exp(rng.normal(0, 0.20, (count, 1)) + rng.normal(0, 0.05, (count, 3))).astype(np.float32)
    take = (rng.uniform(0.45, 0.95, count) * share).astype(np.float32)
    stone = stone.reshape(N, N)
    grain = np.clip(lum / np.maximum(mean.astype(np.float32)[stone], 0.008), 0.3, 2.2)
    # between the stones lie fines, whose colour stays the scan's
    deep = np.percentile(soft[::8, ::8], (18, 45))
    hold = smoothstep(deep[0], deep[1], soft) * take[stone]
    out = np.empty_like(rgb)
    for i in range(3):
        out[..., i] = lerp(rgb[..., i], grain * tone[stone, i], hold)
    print(f"  {count} stones")
    lot = np.random.default_rng(970 + count % 1000).permutation(count).astype(np.float32) / max(count - 1, 1)          # numbers of its own: the tones above stay as they are
    return out, lot[stone]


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


def finish(k, rgb, height, sx, sy, lot, ao, mean, span, relief=1.0, pale=0.24, saturation=1.0):
    """Tones to the wanted mean, occlusion from the scan and from the tile's own hollows, and out to disk."""
    lum = luminance(rgb)
    rgb = lerp(lum[..., None], rgb, saturation)
    rgb *= np.array(mean, np.float32) / rgb.mean((0, 1))
    lum = luminance(rgb)
    rgb *= (np.where(lum > pale, pale + (lum - pale) * 0.35, lum) / np.maximum(lum, 1e-4))[..., None]          # hardly any stone of a cinder pit is pale
    hollow = np.clip((blur(height, 0.012 / PX, WRAP) - height) / 9.0, 0, 1)
    ao = np.clip(ao / np.percentile(ao[::8, ::8], 92), 0, 1) * (1.0 - 0.45 * hollow)
    rgb = np.maximum(rgb, 0.0) * lerp(1.0, ao, 0.45)[..., None]
    rgb *= np.array(mean, np.float32) / rgb.mean((0, 1))
    low, high = span
    colour = np.dstack([rgb, np.clip((height - low) / (high - low), 0, 1)])
    surface = np.clip(np.dstack([0.5 + 0.5 * sx * relief, 0.5 + 0.5 * sy * relief, lot, ao]), 0, 1)
    for suffix, a, b in (("", colour, surface), ("_2k", halve(colour), halve(surface))):          # the smaller ones are what the game loads
        save(os.path.join(OUT, f"T_Road_Stones{k}_Color{suffix}.png"), np.dstack([to_srgb8(a[..., :3], np.random.default_rng(k)), np.rint(a[..., 3] * 255).astype(np.uint8)]))
        save(os.path.join(OUT, f"T_Road_Stones{k}_Surface{suffix}.png"), np.rint(b * 255).astype(np.uint8))
    print(f"  layer {k}: albedo {rgb.mean((0, 1)).round(3)}, height {np.percentile(height[::8, ::8], (1, 50, 99)).round(1)} mm, occlusion {ao.mean():.2f}")


def main():
    started = time.time()
    wanted = [int(a) for a in sys.argv[1:]] or [0, 1, 2, 3]
    if set(wanted) & {0, 1, 2, 3}:
        gravel = Scan(os.path.join(SRC, "rocky_gravel"), "rocky_gravel", 1.81, leaves=True)
    if 0 in wanted or 1 in wanted:
        for k in (0, 1):
            if k not in wanted:
                continue
            rng = np.random.default_rng(400 + k)
            rgb, h, sx, sy, rough, ao = quilt(rng, [(gravel, 1.0, 1.0)], 6, (1.0, 1.9) if k == 0 else (1.15, 2.4))
            rgb, lot = each_stone(rng, h, rgb)
            finish(k, rgb, h, sx, sy, lot, ao, (0.162, 0.068, 0.028) if k == 0 else (0.146, 0.061, 0.027), (-9.0, 11.0))
            print(f"  {time.time() - started:.0f} s", flush=True)
    if 2 in wanted:
        rng = np.random.default_rng(402)
        earth = Scan(os.path.join(POLYHAVEN, "red_dirt_mud_01"), "red_dirt_mud_01", 1.5)
        rgb, h, sx, sy, rough, ao = quilt(rng, [(earth, 1.0, 1.0)], 6, (0.9, 1.3))
        # the stones of the loose layer pressed into it
        g_rgb, g_h, g_sx, g_sy, g_rough, g_ao = quilt(rng, [(gravel, 1.0, 1.0)], 6, (0.8, 1.3))
        press = smoothstep(-0.5, 1.4, fbm(rng, (N, N), 0.45 / PX, 3, 0.5, (True, True)))
        top = smoothstep(0.4, 1.2, g_h - 5.2 + 4.2 * press - 0.25 * h)
        for a, b in ((rgb, g_rgb),):
            a[...] = lerp(a, b * (rgb.mean((0, 1)) / b.mean((0, 1)) * 0.80), top[..., None])
        h, sx, sy, rough, ao = lerp(h, 2.0 + 0.4 * g_h, top), lerp(sx * 0.9, g_sx * 0.7, top), lerp(sy * 0.9, g_sy * 0.7, top), lerp(rough, g_rough, top), lerp(ao, g_ao, top)
        rgb, lot = each_stone(rng, h, rgb, 0.55)
        finish(2, rgb, h, sx, sy, lot, ao, (0.174, 0.086, 0.044), (-7.0, 10.0), 0.85, 0.30)
        print(f"  {time.time() - started:.0f} s", flush=True)
        del earth
    if 3 in wanted:
        rng = np.random.default_rng(403)
        soil = Scan(os.path.join(POLYHAVEN, "brown_mud_dry"), "brown_mud_dry", 1.3, side=2048)
        path = Scan(os.path.join(POLYHAVEN, "grass_path_3"), "grass_path_3", 1.6)
        rgb, h, sx, sy, rough, ao = quilt(rng, [(soil, 0.55, 1.0), (path, 0.45, 1.0)], 6, (1.0, 1.5), 0.05)
        g_rgb, g_h, g_sx, g_sy, g_rough, g_ao = quilt(rng, [(gravel, 1.0, 1.0)], 6, (1.0, 1.9))
        few = smoothstep(-0.2, 1.8, fbm(rng, (N, N), 0.50 / PX, 3, 0.5, (True, True)))
        top = smoothstep(0.3, 1.0, g_h - 8.0 + 5.0 * few)
        rgb = rgb * (np.array((0.140, 0.104, 0.064), np.float32) / rgb.mean((0, 1)))
        rgb = lerp(rgb, g_rgb * (np.array((0.135, 0.062, 0.032), np.float32) / g_rgb.mean((0, 1))), top[..., None])
        h, sx, sy, rough, ao = lerp(h, 3.0 + 0.5 * g_h, top), lerp(sx, g_sx, top), lerp(sy, g_sy, top), lerp(rough, g_rough, top), lerp(ao, g_ao, top)
        straw(rng, rgb, h, sx, sy, 5200, [np.array(c, np.float32) for c in ((0.34, 0.265, 0.145), (0.27, 0.205, 0.110), (0.40, 0.325, 0.190), (0.20, 0.145, 0.080))])
        finish(3, rgb, h, sx, sy, np.clip(0.90 + 0.30 * (rough - rough.mean()), 0.6, 1.0), ao, tuple(rgb.mean((0, 1))), (-9.0, 11.0), 1.0, 0.45)
        print(f"  {time.time() - started:.0f} s", flush=True)


if __name__ == "__main__":
    main()
