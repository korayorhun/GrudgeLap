"""The road's own maps: sections of 11 x 88 m of an old, sun-bleached two-lane highway, which join lengthwise in any
order, turned round or mirrored.
Usage: python road_maps.py [section ...]        (0 to 5; without any, all of them)
Writes Import/World/Road/T_Road_Section<k>_Color.png (sRGB absolute albedo; alpha: loose cover, sand and gravel lying on
the asphalt or in its broken edge) and T_Road_Section<k>_Data.png (R roughness; G height, -24 to +8 mm; B tar, 0.5 at the
band's edge and 0 or 1 three centimetres outside or inside it; A what is left of the paint where a line crosses), 1024 x
8192: u runs across the road from its left edge to its right, v along it.

How it is made. The tone, the grain and the stains come from a photoscan of thirty metres of real road from the air
(Poly Haven aerial_asphalt_01), laid down in two turned copies that are blended where neither shows a mark of its own.
What crews, wheels and frost do is drawn over it at 5.4 mm a pixel: cracks run the way of least resistance round the
scan's stones (a least-cost path, so they fork and wander as real ones do), the tar follows them as a hand would pour it,
fatigue cracks split cells of asphalt one after the other, holes are cut out and filled or shovelled full, the edge breaks off.
Every section starts and ends in the same plain profile (the centre joint at the middle, no other crack), which is why
any two fit together, turned round or mirrored too."""
import math
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor

from scipy import ndimage as ndi

from road_lib import *

W, H = 2048, 16384                       # working size of a section
PX = 11.0 / W                            # metres a pixel, both ways
HALF = 5.5
JOIN = 3.0                               # metres at each end that turn to the common profile
HEIGHT_LOW, HEIGHT_HIGH = -24.0, 8.0     # mm, the range of the data map's G
TAR_REACH = 0.03                         # metres from the band's edge to 0 or 1 in B
GRAIN = 0.40                             # how much of the scan's grain is kept: at a centimetre a pixel its stones come out three times too big
CRACK_OPEN = 5.0                         # mm of height at which the shader opens a crack
SECTIONS = 6
WHEELS = (1.95, 3.50)                    # metres from the centre line to the wheel paths; the lane's middle between them
LANE = 2.72
LINE = 4.175                             # metres from the centre line to the middle of the white line (road_fork.py LINE)
SEAM = 4.47                              # where the lanes' newer mat ends (road_shaders.py SEAM); outside it the old road lies on as a paved shoulder

# Linear albedos.
ASPHALT = np.array([0.206, 0.189, 0.166], np.float32)          # sun-bleached, a little warm
BITUMEN = np.array([0.030, 0.028, 0.026], np.float32)          # what a fresh break or a deep crack shows
TAR = np.array([0.122, 0.115, 0.105], np.float32)              # old crack sealant, greyed by dust and wheels: about two thirds of the road's own tone, as in photographs of the valley's roads. Asphalt() in road_shaders.py mixes the same tone close to the eye
DUST = srgb(158, 134, 110)                                       # what blows off the shoulder and the land
SOIL = srgb(104, 82, 62)
ROT = np.array([0.074, 0.062, 0.036], np.float32)               # where weeds have stood and rotted
MOSS = np.array([0.118, 0.118, 0.044], np.float32)              # what grows in a joint nobody drives on
VERGE = np.array([0.150, 0.070, 0.036], np.float32)             # the shoulder's packed cinder next to the asphalt, dust and all
CINDER = np.array([srgb(*c) for c in ((132, 66, 36), (118, 58, 34), (98, 56, 40), (84, 52, 42), (62, 46, 40), (150, 84, 46), (140, 112, 88))])

x_m = (np.arange(W, dtype=np.float32) + 0.5) * PX - HALF        # metres right of the centre line, by column
v_m = (np.arange(H, dtype=np.float32) + 0.5) * PX               # metres along, by row


def metres(v):
    return v / PX


def ends(width=JOIN):
    """0 at both ends of the section, 1 from width metres in."""
    return (smoothstep(0.0, width, v_m) * smoothstep(0.0, width, 88.0 - v_m)).astype(np.float32)[:, None]


def smooth_line(a, sigma):
    return ndi.gaussian_filter1d(a.astype(np.float32), sigma, mode="nearest")


# ---- the scan underneath ---------------------------------------------------------------------------------

class Scan:
    """aerial_asphalt_01 at the section's scale: its grain (each pixel over the mean of the hand's breadth round it), its
    own broad tones, its warmth, and where it carries marks (skids, cracks, blots) that must not come back too often."""
    def __init__(self):
        cache = os.path.join(SRC, "aerial_asphalt_01", f"clean_{int(PX * 1e6)}.npz")
        if os.path.exists(cache):
            with np.load(cache) as z:
                self.grain, self.tone, self.warm, self.marks = (z[k] for k in ("grain", "tone", "warm", "marks"))
            self.side = self.grain.shape[0]
            return
        from PIL import Image
        Image.MAX_IMAGE_PIXELS = None
        side = int(round(30.0 / PX / 8)) * 8
        with Image.open(os.path.join(SRC, "aerial_asphalt_01", "aerial_asphalt_01_diff_8k.jpg")) as im:
            rgb = np.asarray(im.convert("RGB").resize((side, side), Image.LANCZOS))
        lin = to_linear(rgb)
        lum = luminance(lin)
        wrap = ("wrap", "wrap")
        near, wide = blur(lum, 0.12 / PX, wrap), blur(lum, 1.6 / PX, wrap)
        self.side = side
        self.grain = np.clip(lum / near, 0.25, 3.0).astype(np.float16)
        self.tone = np.clip(near / wide, 0.5, 1.6).astype(np.float16)
        warm = blur(lin[..., 0], 0.05 / PX, wrap) / np.maximum(blur(lin[..., 2], 0.05 / PX, wrap), 1e-3)
        self.warm = np.clip(warm / float(np.mean(warm)), 0.7, 1.6).astype(np.float16)
        # marks: cracks and blots (dark over a finger's breadth), skids (dark over a hand's), stains of another colour
        crack = smoothstep(0.78, 0.66, blur(lum, 0.012 / PX, wrap) / blur(lum, 0.25 / PX, wrap))
        crack = smoothstep(0.10, 0.35, blur(crack, 0.020 / PX, wrap))
        skid = smoothstep(0.90, 0.82, blur(lum, 0.06 / PX, wrap) / wide)
        colour = smoothstep(1.16, 1.40, self.warm.astype(np.float32))
        marks = np.clip(blur(np.maximum(np.maximum(crack, skid), colour), 0.06 / PX, wrap) * 2.5, 0, 1)
        # other asphalt laid over them, twice, from places without any
        for oy, ox in ((0.37, 0.21), (0.61, 0.47), (0.18, 0.73)):
            shift = (int(oy * side), int(ox * side))
            put = marks * (1.0 - np.roll(marks, shift, (0, 1)))
            for name in ("grain", "tone", "warm"):
                layer = getattr(self, name).astype(np.float32)
                setattr(self, name, lerp(layer, np.roll(layer, shift, (0, 1)), put).astype(np.float16))
            marks = marks - put
        self.marks = marks.astype(np.float16)
        np.savez(cache, grain=self.grain, tone=self.tone, warm=self.warm, marks=self.marks)

    def lay(self, rng, h=H, w=W):
        """A copy over the whole section: a random offset, one of the eight turns and mirrorings."""
        oy, ox = rng.integers(0, self.side, 2)
        turn, flip = int(rng.integers(0, 4)), bool(rng.integers(0, 2))
        rows, cols = (np.arange(h) + oy) % self.side, (np.arange(w) + ox) % self.side
        out = []
        for layer in (self.grain, self.tone, self.warm, self.marks):
            a = np.rot90(layer, turn)
            a = a[:, ::-1] if flip else a
            out.append(a[np.ix_(rows, cols)].astype(np.float32))
        return out


def ground(rng, scan):
    """Two copies of the scan, each covering the other's marks. Returns the grain, the tone and the warmth."""
    a, b = scan.lay(rng), scan.lay(rng)
    mask = smoothstep(-0.35, 0.35, fbm(rng, (H, W), metres(1.6), 3) + 2.4 * (a[3] - b[3]))
    grain, tone, warm = (lerp(p, q, mask) for p, q in zip(a[:3], b[:3]))
    return grain / np.float32(np.mean(grain)), tone, warm


# ---- cracks, tar, patches, the edge ----------------------------------------------------------------------

class Section:
    def __init__(self, k, scan):
        self.k = k
        self.rng = rng = np.random.default_rng(1989_00 + k)
        # What came later draws its numbers here: the first generator's order is what every crack and patch hangs on.
        self.own = np.random.default_rng((1989_00 + k, 94))
        # The mended places and the broken lip have a generator each, for the same reason.
        self.mends = np.random.default_rng((1989_00 + k, 95))
        self.lip = np.random.default_rng((1989_00 + k, 96))
        self.wand = np.random.default_rng((1989_00 + k, 97))                             # where the sealing hand skipped a stretch
        self.old = np.random.default_rng((1989_00 + k, 98))                              # the paved shoulder and what has gone from its rim
        self.scan = scan
        self.grain, self.tone, self.warm = ground(rng, scan)
        self.resist = np.clip(self.grain, 0.4, 1.8) + 0.25 * noise(rng, (H, W), 2.2)       # bright stones hold, the dark mortar gives
        self.crack = np.zeros((H, W), np.float32)            # mm deep, a V about each crack
        self.open = np.zeros((H, W), np.float32)             # the share of a pixel that a crack takes
        self.lips = np.zeros((H, W), np.float32)             # the broken edges of open cracks, 0..1
        self.tar = np.full((H, W), -TAR_REACH, np.float32)   # metres inside (+) or outside (-) the poured bands
        self.old_tar = np.full((H, W), -TAR_REACH, np.float32)   # the same, only of tar poured before the lines were painted
        self.new = np.zeros((H, W), np.float32)              # patches of other asphalt, 0..1
        self.shade = np.ones((H, W), np.float32)             # what multiplies the asphalt's albedo
        self.level = np.zeros((H, W), np.float32)            # mm, broad height: patches, sunk cells
        self.bare = np.zeros((H, W), np.float32)             # popped-out asphalt, 0..1
        self.said = []
        self.taken = []                                      # (x0, x1, v0, v1) of patches and fatigued places

    # A crack: rows ys, columns xs (floats), one point a pixel or so along it.
    def draw(self, ys, xs, width_mm, taper=(True, True), sway=0.45, limit=None):
        """An open crack whose width (mm) breathes along it. The V it leaves in the height is 18 mm of flank to 12 mm of
        depth, so that it stands CRACK_OPEN deep exactly as far out as the crack is wide."""
        rng, n = self.rng, len(ys)
        if n < 6:
            return
        w = width_mm * np.exp(sway * noise1(rng, n, metres(0.35), 5))
        s = np.arange(n, dtype=np.float32) * PX
        length = s[-1]
        if taper[0]:
            w = w * smoothstep(0.0, min(0.5, length * 0.4), s)
        if taper[1]:
            w = w * smoothstep(0.0, min(0.5, length * 0.4), length - s)
        if limit is not None:
            w = w * limit
        depth = np.where(w > 0.3, CRACK_OPEN + 0.5 * w / 18.0 * 12.0, CRACK_OPEN * w / 0.3)
        stamp_max(self.crack, ys, xs, np.minimum(depth, 16.0), 12.0 / (0.018 / PX))
        share = np.minimum(w / (PX * 1000.0), 1.0)
        stamp_max(self.open, ys, xs, share + np.maximum(w / (PX * 1000.0) - 1.0, 0.0) * 0.5, np.maximum(share, 0.2))
        stamp_max(self.lips, ys, xs, np.clip(w / 9.0, 0.0, 1.0), 1.0 / (0.028 / PX))

    def pour(self, ys, xs, width_m, wobble=0.004, skip=0.0, blobs=True, hold=None, onto=None):
        """Sealant over a crack: a hand follows it, smoother than it runs, 3 to 8 cm wide, with a blob where the wand
        stopped and now and then a stretch of some metres missed. Between two gaps the band keeps its width and it stops blunt: thinning out to a point it was a brush stroke, and gaps
        a pace apart left loose dabs. hold: rows' share of the crack that is sealed whatever chance says.
        onto: the fields it is laid on, the tar unless told otherwise."""
        rng, n = self.rng, len(ys)
        if n < 8:
            return
        hand = metres(0.07)
        sy, sx = smooth_line(ys, hand) + metres(wobble) * noise1(rng, n, metres(0.6), 2), smooth_line(xs, hand) + metres(wobble) * noise1(rng, n, metres(0.6), 2)
        half = 0.5 * width_m * np.exp(0.17 * noise1(rng, n, metres(0.5), 3)) + 0.0022 * noise1(rng, n, metres(0.03), 3, 0.8)
        gate = once = np.ones(n, np.float32)
        fields = (self.tar,) if onto is None else onto
        if skip > 0.0:
            hole = noise1(rng, n, metres(1.6), 2)
            missed = noise1(self.wand, n, metres(6.0), 2)
            once, gate = smoothstep(0.0, 0.10, np.quantile(hole, 1.0 - skip) - hole), smoothstep(0.0, 0.02, np.quantile(missed, 1.0 - skip) - missed)
            if hold is not None:
                once, gate = np.maximum(once, hold), np.maximum(gate, hold)
        if blobs:
            # Lays nothing. The first generator once drew here for both ends of every gap it had chosen itself, and all that is laid after this hangs on its order.
            for _ in range(int(np.count_nonzero(np.diff(np.concatenate(([0], (half * once > 0.006).astype(np.int8), [0])))))):
                if rng.random() < 0.6:
                    rng.uniform(1.05, 1.5, len(fields))
        keep = (gate > 0.02) & (half > 0.006)
        half = half * (0.75 + 0.25 * gate)
        for field in fields:
            stamp_max(field, sy[keep], sx[keep], half[keep], PX, floor=-TAR_REACH)
        if blobs:
            for i in np.flatnonzero(np.diff(np.concatenate(([0], keep.astype(np.int8), [0]))) != 0):
                i = min(max(int(i), 0), n - 1)
                for field in fields if self.wand.random() < 0.6 else ():
                    stamp_max(field, sy[i:i + 1], sx[i:i + 1], np.array([0.5 * width_m * self.wand.uniform(1.0, 1.25)]), PX, floor=-TAR_REACH)

    def seal_joint(self, ys, xs, hold):
        """The centre joint's sealant, poured before the lines were painted: a matt, dark grey band of 40 to 60 mm in runs of some ten metres, broken off now and then, blunt, into the open
        joint. hold: 1 at the section's ends, where every section has the same band."""
        rng, n = self.own, len(ys)
        free = 1.0 - hold
        hand = metres(0.10)
        sy, sx = smooth_line(ys, hand), smooth_line(xs, hand) + metres(0.005) * free * noise1(rng, n, metres(0.8), 3)
        half = 0.0245 * np.exp(free * (0.17 * noise1(rng, n, metres(1.1), 3) + 0.10 * noise1(rng, n, metres(0.12), 3))) + 0.0030 * noise1(rng, n, metres(0.03), 3, 0.8)
        lost = noise1(rng, n, metres(9.0), 2)
        bare = float(rng.uniform(0.12, 0.34))
        gate = np.maximum(smoothstep(0.0, 0.03, np.quantile(lost, 1.0 - bare) - lost), hold)
        half = half * (0.7 + 0.3 * gate)
        keep = (gate > 0.02) & (half > 0.004)
        for field in (self.tar, self.old_tar):
            stamp_max(field, sy[keep], sx[keep], half[keep], PX, floor=-TAR_REACH)

    def across(self, v, x0=-HALF, x1=HALF, lean=0.0, wander=0.07):
        """The course of a thermal crack across the road at v metres, from x0 to x1."""
        rng = self.rng
        c0, c1 = max(int((x0 + HALF) / PX), 0), min(int((x1 + HALF) / PX), W)
        n = c1 - c0
        span = metres(1.1)
        r0 = int(np.clip(metres(v) - span, 0, H - 2 * span - 1))
        cost = self.resist[r0:r0 + int(2 * span), c0:c1]
        t = np.linspace(-0.5, 0.5, n, dtype=np.float32)
        target = metres(v) - r0 + metres(lean) * t * (x1 - x0) / 11.0 + metres(wander) * noise1(rng, n, metres(2.6), 3)
        path = least_path(cost, target, pull=0.0009, bend=0.30)
        return path.astype(np.float32) + r0, np.arange(c0, c1, dtype=np.float32)

    def along(self, x, v0, v1, wander=0.08, cell=4.5, to=None):
        """The course of a crack along the road near x metres, from v0 to v1 metres."""
        rng = self.rng
        r0, r1 = int(max(metres(v0), 0)), int(min(metres(v1), H))
        n = r1 - r0
        span = metres(0.6)
        c0 = int(np.clip(metres(x + HALF) - span, 0, W - 2 * span - 1))
        cost = self.resist[r0:r1, c0:c0 + int(2 * span)].T
        target = metres(x + HALF) - c0 + metres(wander) * noise1(rng, n, metres(cell), 4)
        if to is not None:                    # runs to a fixed line at the section's ends
            fade = smoothstep(0.0, JOIN * 2, v_m[r0:r1]) * smoothstep(0.0, JOIN * 2, 88.0 - v_m[r0:r1])
            target = lerp(np.full(n, metres(to + HALF) - c0, np.float32), target, fade)
        path = least_path(cost, target, pull=0.0012, bend=0.30)
        return np.arange(r0, r1, dtype=np.float32), path.astype(np.float32) + c0

    def branch(self, ys, xs, width_mm, reach=(0.25, 1.6)):
        """A side crack leaving a crack at a random point, running off at an angle and dying out."""
        rng = self.rng
        i = int(rng.integers(len(ys) // 12 + 1, len(ys) - len(ys) // 12 - 1))
        a = max(i - 20, 0), min(i + 20, len(ys) - 1)
        heading = math.atan2(ys[a[1]] - ys[a[0]], xs[a[1]] - xs[a[0]]) + rng.choice((-1, 1)) * rng.uniform(0.35, 1.1) + (math.pi if rng.random() < 0.5 else 0.0)
        n = int(metres(rng.uniform(*reach)))
        turn = np.cumsum(noise1(rng, n, metres(0.10), 4) * 0.020) + 0.5 * noise1(rng, n, metres(0.03), 2)
        by, bx = ys[i] + np.cumsum(np.sin(heading + turn)), xs[i] + np.cumsum(np.cos(heading + turn))
        ok = (by > 1) & (by < H - 2) & (bx > 1) & (bx < W - 2)
        stop = int(np.argmin(ok)) if not ok.all() else n
        by, bx = by[:stop].astype(np.float32), bx[:stop].astype(np.float32)
        self.draw(by, bx, width_mm, (False, True))
        return by, bx

    def free(self, x0, x1, v0, v1, margin=0.8):
        return all(x1 + margin < a or x0 - margin > b or v1 + margin < c or v0 - margin > d for a, b, c, d in self.taken)

    def fatigue(self, x, v, across, along, cell, width_mm, pop=0.03, strong=1.0):
        """Alligator cracking: cells of asphalt split one after the other, each split running from side to side of the
        cell it breaks, so that cracks meet at T-junctions as they do in the road. cell: metres across a piece in the
        middle of the place; the pieces grow and the cracks close towards its rim."""
        rng = self.rng
        h, w = int(metres(along)), int(metres(across))
        r0, c0 = int(np.clip(metres(v) - h / 2, 2, H - h - 2)), int(np.clip(metres(x + HALF) - w / 2, 0, W - w))
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        d = np.sqrt(((yy / h - 0.5) * 2) ** 2 + ((xx / w - 0.5) * 2) ** 2) + 0.16 * fbm(rng, (h, w), metres(0.7), 3)
        if c0 == 0 or c0 + w >= W:             # runs out under the edge
            side = (xx if c0 == 0 else w - xx) / w
            d = np.sqrt(((yy / h - 0.5) * 2) ** 2 + side ** 2) + 0.16 * fbm(rng, (h, w), metres(0.7), 3)
        core = smoothstep(1.0, 0.45, d)
        # what bends a split: broad for the long ones, a stone's breadth for all; gentle enough that no split closes on itself
        broad, close = fbm(rng, (h, w), metres(0.28), 2, 0.5).ravel(), fbm(rng, (h, w), metres(0.045), 3, 0.7).ravel()
        breath = fbm(rng, (h, w), metres(0.10), 3, 0.6)
        label = np.zeros(h * w, np.int32)
        cells = [(np.arange(h * w, dtype=np.int64), 0)]
        flat_core = core.ravel()
        ry, rx = yy.ravel(), xx.ravel()
        count = 1
        while cells:
            idx, gen = cells.pop()
            m = float(flat_core[idx].mean())
            if m < 0.03:
                continue
            size = cell / PX * lerp(2.6, 1.0, m) * math.exp(0.35 * rng.standard_normal())
            if len(idx) < size * size * 1.35:
                continue
            y, q = ry[idx], rx[idx]
            dy, dx = y - y.mean(), q - q.mean()
            # across the piece's long axis, a little off it
            angle = 0.5 * math.atan2(2 * float((dy * dx).mean()), float((dx * dx).mean() - (dy * dy).mean())) + rng.normal(0, 0.30)
            extent = math.sqrt(len(idx))
            f = dx * math.cos(angle) + dy * math.sin(angle) - rng.normal(0, 0.09) * extent
            f = f + broad[idx] * min(0.05 * extent, 7.0) + close[idx] * min(0.035 * extent, 1.3)
            y0, x0, y1, x1 = int(y.min()), int(q.min()), int(y.max()) + 1, int(q.max()) + 1
            local = np.zeros((y1 - y0, x1 - x0), np.int8)
            local[(y - y0).astype(np.int64), (q - x0).astype(np.int64)] = np.where(f > 0, 1, 2)
            for a, b in ((1, 2), (2, 1)):                            # what the split cut off goes to the other side
                part, found = ndi.label(local == a)
                if found > 1:
                    sizes = np.bincount(part.ravel())
                    sizes[0] = 0
                    local[(part > 0) & (part != int(np.argmax(sizes)))] = b
            side = local[(y - y0).astype(np.int64), (q - x0).astype(np.int64)] == 1
            a, b = idx[side], idx[~side]
            if len(a) < 40 or len(b) < 40:
                continue
            edge = np.zeros(local.shape, bool)
            edge[:, 1:] |= (local[:, 1:] * local[:, :-1]) == 2
            edge[1:, :] |= (local[1:, :] * local[:-1, :]) == 2
            ey, ex = np.nonzero(edge)
            ey, ex = ey + y0, ex + x0
            wmm = width_mm * strong * max(0.93 ** gen, 0.6) * (0.25 + 0.75 * core[ey, ex]) * np.exp(0.40 * breath[ey, ex])
            depth = np.where(wmm > 0.3, CRACK_OPEN + 0.5 * wmm / 18.0 * 12.0, CRACK_OPEN * wmm / 0.3)
            gy, gx = (ey + r0).astype(np.float32), (ex + c0).astype(np.float32)
            share = wmm / (PX * 1000.0)
            stamp_max(self.crack, gy, gx, np.minimum(depth, 15.0), 12.0 / (0.018 / PX))
            stamp_max(self.open, gy, gx, np.minimum(share, 1.6), np.maximum(np.minimum(share, 1.0), 0.2))
            stamp_max(self.lips, gy, gx, np.clip(wmm / 8.0, 0, 1), 1.0 / (0.030 / PX))
            label[a] = count
            count += 1
            cells += [(a, gen + 1), (b, gen + 1)]
        label = label.reshape(h, w)
        # each piece sits a little higher or lower, a little paler or darker, and a few have come out
        step = rng.normal(0, 1.0, count).astype(np.float32)
        tint = np.exp(rng.normal(0, 0.05, count)).astype(np.float32)
        out = (rng.random(count) < pop).astype(np.float32)
        area = np.bincount(label.ravel(), minlength=count)
        out[area > (cell / PX) ** 2 * 3] = 0
        view = (slice(r0, r0 + h), slice(c0, c0 + w))
        self.level[view] += core * (step[label] * 1.0 - 1.2 * strong)
        self.shade[view] *= lerp(1.0, tint[label] * lerp(1.0, 0.90, strong), core)
        gone = blur(out[label] * (core > 0.55), 1.2)
        gone = smoothstep(0.35, 0.65, gone + 0.12 * noise(rng, (h, w), 2.5))
        self.bare[view] = np.maximum(self.bare[view], gone)
        self.taken.append((x - across / 2, x + across / 2, v - along / 2, v + along / 2))
        self.said.append(f"fatigue {across:.1f}x{along:.1f} m at {x:.1f},{v:.0f} ({count} pieces)")

    def mend(self, places):
        """One mended place a section, of those that were found: a sawn field in every other section, a filled hole in the rest."""
        mends, cut = self.mends, self.k % 2 == 0
        for i, at in enumerate(mends.permutation(len(places))[:2]):
            x, v0, across, along = places[at]
            if i == 0 and cut:
                self.patch(x, v0, across, along, mends.uniform(0.74, 0.82), True)
                if mends.random() < 0.7:                                                 # it has failed at a corner and was filled again
                    self.patch(x + mends.choice((-0.5, 0.5)) * across * 0.8, v0 + mends.choice((-0.5, 0.5)) * along * 0.9, mends.uniform(0.5, 0.8), mends.uniform(0.6, 1.1), mends.uniform(0.72, 0.78), False)
            elif i == 0:
                self.patch(x, v0, min(across, 1.7), min(along, 2.8), mends.uniform(0.70, 0.78), False)
            elif mends.random() < 0.4:
                self.patch(x, v0, mends.uniform(0.4, 0.7), mends.uniform(0.5, 1.0), mends.uniform(0.72, 0.80), False)

    def patch(self, x, v, across, along, tone, cut):
        """A place mended with another asphalt. cut: a field sawn out and filled, its rim ragged by two or three centimetres, its joint a smear of sealant and a hairline that come and go; otherwise
        a hole shovelled full and rolled by the traffic, a lump without a straight side. Nothing may stand there as a drawn frame. What tells it from a shadow is its edge, dark with binder nearly
        all the way round, and another, finer stone in one tone inside: with a tone that drifted and a rim here and there it was a cloud on the road (0.95)."""
        rng = self.mends
        turn = math.radians(rng.normal(0, 2.0) if cut else rng.uniform(-30, 30))
        r0, r1 = int(max(metres(v - along / 2 - 0.6), 0)), int(min(metres(v + along / 2 + 0.6), H))
        c0, c1 = int(max(metres(x + HALF - across / 2 - 0.6), 0)), int(min(metres(x + HALF + across / 2 + 0.6), W))
        view, shape = (slice(r0, r1), slice(c0, c1)), (r1 - r0, c1 - c0)
        yy, xx = v_m[r0:r1][:, None] - v, x_m[c0:c1][None, :] - x
        a, b = xx * math.cos(turn) + yy * math.sin(turn), -xx * math.sin(turn) + yy * math.cos(turn)
        if cut:
            a = a + rng.normal(0, 0.03) * b                                              # no saw keeps two sides quite parallel
        bend = rng.uniform(0.05, 0.14) if cut else 0.5 * min(across, along) * rng.uniform(0.7, 1.0)
        qa, qb = np.abs(a) - across / 2 + bend, np.abs(b) - along / 2 + bend
        d = bend - np.hypot(np.maximum(qa, 0.0), np.maximum(qb, 0.0)) - np.minimum(np.maximum(qa, qb), 0.0)          # metres inside
        if cut:
            d = d + 0.012 * fbm(rng, shape, metres(0.15), 3, 0.6) + 0.012 * noise(rng, shape, metres(0.8))
        else:
            d = d + 0.080 * fbm(rng, shape, metres(0.55), 4, 0.55)
        inside = smoothstep(-0.010, 0.012, d + 0.008 * noise(rng, shape, metres(0.022)))
        for field, rest in ((self.crack, 0.0), (self.open, 0.0), (self.lips, 0.0), (self.tar, -TAR_REACH), (self.old_tar, -TAR_REACH), (self.bare, 0.0)):
            field[view] = lerp(field[view], np.float32(rest), inside)
        # its own stones: evener than the road's in a rolled field, coarser and more open in what was shovelled in
        grain, _, warm, _ = self.scan.lay(rng, *shape)
        self.grain[view] = lerp(self.grain[view], np.clip(1.0 + (0.5 if cut else 1.3) * (grain - 1.0), 0.2, 3.0), inside)
        self.warm[view] = lerp(self.warm[view], 1.0 + 0.5 * (warm - 1.0) + rng.uniform(0.0, 0.10), inside)            # a trace browner than the bleached road, never bluer: dark and blue is a shadow
        broad, close = np.clip(fbm(rng, shape, metres(0.9), 2), -2.0, 2.0), np.clip(fbm(rng, shape, metres(0.085), 3, 0.8), -2.0, 2.0)
        filling = tone * (1.0 + 0.020 * broad + (0.05 if cut else 0.09) * close)
        wheel = np.clip(sum(np.exp(-((np.abs(x_m[c0:c1]) - w) / 0.27) ** 2) for w in WHEELS), 0, 1)[None, :]
        polish = 0.25 * wheel * smoothstep(-1.4, 0.6, noise(rng, shape, (metres(1.8), metres(0.35))) + 0.5 * close)
        filling = lerp(filling, 1.02 + 0.05 * close, polish)
        self.shade[view] = lerp(self.shade[view], filling, inside)
        # the binder that ran over the rim, nearly all the way round
        self.shade[view] *= 1.0 - 0.26 * np.exp(-((d - 0.006) / 0.030) ** 2) * smoothstep(-1.2, 0.2, noise(rng, shape, metres(0.7)))
        self.new[view] = np.maximum(self.new[view], inside)
        self.level[view] = lerp(self.level[view], 3.0 * smoothstep(0.0, 0.10, d) - 1.0 + 1.0 * noise(rng, shape, metres(0.8)), inside)
        if cut:
            # One closed line, the outline itself: sealed over a good half of its length, thin enough for the stones' tops to stand through it, and worn away over the rest, where the joint is a hairline.
            lost = noise(rng, shape, metres(1.0)) + 0.35 * noise(rng, shape, metres(0.22))
            band = 0.016 + 0.004 * noise(rng, shape, metres(0.4)) - np.abs(d)
            left = lerp(0.0013, -0.012, smoothstep(-0.15, 0.55, lost))                    # metres: the map's tar is half there at 0
            self.tar[view] = np.maximum(self.tar[view], np.minimum(band, left))
            gap = np.clip(1.3 + 1.4 * noise(rng, shape, metres(0.35)), 0.0, 4.0) * smoothstep(-0.6, 0.6, lost)      # mm
            off = np.abs(d) / PX
            self.crack[view] = np.maximum(self.crack[view], np.where(gap > 0.3, CRACK_OPEN + 0.5 * gap / 18.0 * 12.0, CRACK_OPEN * gap / 0.3) - off * PX * 12.0 / 0.018)
            self.open[view] = np.maximum(self.open[view], gap / (PX * 1000.0) - off * np.maximum(gap / (PX * 1000.0), 0.2))
        self.said.append(f"{'field' if cut else 'filled hole'} {across:.1f}x{along:.1f} m at {x:.1f},{v:.0f} tone {tone:.2f}")

    def spent(self, x, v, across, along, sealed):
        """Lays nothing. It draws the numbers that a patch took from the first generator while patches were laid with it, so that all that is laid after them stays in its place, and keeps the place free."""
        rng, nowhere = self.rng, np.zeros((1, 1), np.float32)
        turn = math.radians(rng.normal(0, 0.8))
        shape = (int(min(metres(v + along / 2 + 0.4), H)) - int(max(metres(v - along / 2 - 0.4), 0)), int(min(metres(x + HALF + across / 2 + 0.4), W)) - int(max(metres(x + HALF - across / 2 - 0.4), 0)))
        fbm(rng, shape, metres(0.12), 3), noise(rng, shape, metres(0.9)), self.scan.lay(rng, 1, 1), fbm(rng, shape, metres(0.9), 3), noise(rng, shape, metres(0.8))
        corner = [(-across / 2, -along / 2), (across / 2, -along / 2), (across / 2, along / 2), (-across / 2, along / 2)]
        for i in range(4):
            (ax, ay), (bx, by) = corner[i], corner[(i + 1) % 4]
            n = int(metres(math.hypot(bx - ax, by - ay)))
            t = np.linspace(0, 1, n, dtype=np.float32)
            lx, ly = lerp(ax, bx, t) + 0.004 * noise1(rng, n, metres(0.10), 3), lerp(ay, by, t) + 0.004 * noise1(rng, n, metres(0.10), 3)
            px, py = metres(x + lx * math.cos(turn) - ly * math.sin(turn) + HALF), metres(v + lx * math.sin(turn) + ly * math.cos(turn))
            ok = (px > 1) & (px < W - 2) & (py > 1) & (py < H - 2)
            if ok.sum() < 10:
                continue
            noise1(rng, int(ok.sum()), metres(0.35), 5)
            if sealed:
                self.pour(py[ok], px[ok], rng.uniform(0.055, 0.085), skip=0.04, onto=(nowhere,))
        self.taken.append((x - across / 2, x + across / 2, v - along / 2, v + along / 2))

    def edge(self):
        """Where the asphalt ends: 3 to 20 cm short of the mesh's edge, in scallops, with cracks behind the worst bites.
        Returns the metres inside the broken edge (negative: gone) and the cover of gravel and sand."""
        rng = self.rng
        inside = np.empty((H, W), np.float32)
        fade = ends()[:, 0]
        self.bites = {}
        for side in (-1, 1):
            bite = 0.055 + 0.022 * noise1(rng, H, metres(5.0), 4, 0.6)
            for _ in range(int(rng.integers(9, 15))):                                    # a wheel drops off, a piece breaks away
                centre, length, deep = rng.uniform(2, 86), rng.uniform(0.35, 2.6), rng.uniform(0.05, 0.17) if rng.random() < 0.85 else rng.uniform(0.2, 0.30)
                t = np.abs(v_m - centre) / (length / 2)
                bite = np.maximum(bite, np.where(t < 1, deep * np.sqrt(np.maximum(1 - t ** 2.4, 0)) + 0.03, 0))
                if deep > 0.10 and rng.random() < 0.7:                                    # the next piece to go: a crack round it
                    n = int(metres(length * 1.7))
                    s = np.linspace(-1, 1, n, dtype=np.float32)
                    away = deep + 0.04 + rng.uniform(0.08, 0.22) * np.sqrt(np.maximum(1 - s * s, 0)) + 0.008 * noise1(rng, n, metres(0.12), 4)
                    ys, xs = metres(centre + s * length * 0.85), metres(side * (HALF - away) + HALF)
                    ok = (ys > 2) & (ys < H - 3)
                    self.draw(ys[ok].astype(np.float32), xs[ok].astype(np.float32), rng.uniform(3, 7), (False, False))
            bite = lerp(0.06, np.clip(bite, 0.02, 0.33), fade)
            # No edge of an old road runs straight: over a third of the length it has gone back by one to four hands, in reaches of some ten metres, and wheels have broken out what was left between.
            # Nothing of it comes near the white line.
            gone = 0.30 * smoothstep(0.25, 1.55, noise1(self.old, H, metres(11.0), 3, 0.5)) + 0.26 * smoothstep(0.75, 1.55, noise1(self.old, H, metres(2.8), 3, 0.55))
            bite = np.minimum(bite + fade * gone, 0.78)
            self.bites[side] = bite
            half = slice(0, W // 2) if side < 0 else slice(W // 2, W)
            inside[:, half] = HALF - np.abs(x_m[half])[None, :] - bite[:, None]
        near = np.abs(x_m) > HALF - 0.7
        cols = np.flatnonzero(near)
        for part in (cols[cols < W // 2], cols[cols >= W // 2]):
            view = (slice(None), slice(part[0], part[-1] + 1))
            shape = (H, len(part))
            teeth = 0.010 * fbm(rng, shape, metres(0.045), 3, 0.7) + 0.012 * noise(rng, shape, metres(0.16))
            # Teeth of one size along the whole road are a drawn line: here the rim is nearly smooth, there it is chewed, with bites of a foot among the small ones.
            chewed = lerp(0.6, lerp(0.25, 1.5, smoothstep(-0.9, 1.3, noise1(self.lip, H, metres(3.5), 2))), fade)[:, None]
            inside[view] += chewed * (teeth + fade[:, None] * 0.013 * fbm(self.lip, shape, (metres(0.40), metres(0.30)), 2))
        for side, part in ((-1, slice(0, int(metres(HALF - SEAM)))), (1, slice(W - int(metres(HALF - SEAM)), W))):
            shape = (H, part.stop - part.start)
            deep = smoothstep(0.12, 0.40, self.bites[side])[:, None]
            inside[:, part] += deep * (0.050 * fbm(self.old, shape, (metres(0.55), metres(0.30)), 4, 0.6))
        return inside

    def shoulders(self):
        """Outside the white line lies the road as it was before the lanes were laid anew over it: a joint along the new mat's edge, open or sealed by stretches, the old asphalt beyond it cracked
        across every few metres and along, its cracks never sealed."""
        # The makers of cracks draw from self.rng; what lies here takes its own numbers, so that every crack in the lanes stays in its place.
        lanes, self.rng = self.rng, self.old
        rng, rows = self.old, np.arange(H, dtype=np.float32)
        steady = ends(6.0)[:, 0]
        self.seams = {}
        for side in (-1, 1):
            at = SEAM + steady * np.clip(0.011 * noise1(rng, H, metres(7.0), 2) + 0.004 * noise1(rng, H, metres(0.45), 3), -0.030, 0.030)
            self.seams[side] = at
            xs = metres(side * at + HALF).astype(np.float32)
            self.draw(rows, xs, 8.0, (False, False), limit=lerp(0.6, smoothstep(-1.3, 0.8, noise1(rng, H, metres(3.5), 3)), steady))
            self.pour(rows, xs, 0.050, skip=0.62, hold=None)
            for _ in range(int(rng.integers(3, 7))):
                self.branch(rows[2000:-2000], xs[2000:-2000], 3.0, (0.2, 0.7))
            inner, outer = (SEAM + 0.01, HALF) if side > 0 else (-HALF, -SEAM - 0.01)
            v = rng.uniform(1.5, 4.0)
            while v < 85.5:
                ys, xs = self.across(v, inner, outer, rng.normal(0.0, 2.5), 0.05)
                wide = rng.uniform(3.0, 9.0)
                self.draw(ys, xs, wide, (False, False))
                for _ in range(int(rng.integers(0, 3))):
                    self.branch(ys, xs, 0.6 * wide, (0.15, 0.6))
                v += rng.uniform(1.4, 7.5)
            for _ in range(int(rng.integers(2, 5))):                                         # along it, where it bends over its broken foot
                v0 = rng.uniform(3.0, 72.0)
                ys, xs = self.along(side * rng.uniform(4.72, 5.12), v0, min(v0 + rng.uniform(4.0, 18.0), 85.0), 0.07, 3.0)
                self.draw(ys, xs, rng.uniform(4.0, 9.0))
                for _ in range(int(rng.integers(2, 7))):
                    self.branch(ys, xs, 3.5, (0.15, 0.5))
            for _ in range(int(rng.integers(1, 3))):                                         # and broken into pieces here and there
                across, along = rng.uniform(0.70, 0.95), rng.uniform(1.8, 7.0)
                v0 = rng.uniform(8.0, 80.0)
                if self.free(side * 5.0 - across / 2, side * 5.0 + across / 2, v0 - along / 2, v0 + along / 2, 0.5):
                    self.fatigue(side * (HALF - 0.05 - across / 2), v0, across, along, rng.uniform(0.10, 0.17), rng.uniform(6.0, 9.0), pop=0.06)
        self.rng = lanes

    # ---- the whole road ----------------------------------------------------------------------------------

    def build(self):
        rng = self.rng
        # the joint between the two lanes' paving, nearly straight beside the line: open a finger's breadth, most of its length sealed
        ys, xs = self.along(rng.choice((-1, 1)) * 0.10, 0, 88, wander=0.03, cell=9.0, to=0.0)
        xs = lerp(xs, smooth_line(xs, metres(2.2)), 0.72)                                 # the edge of a paver's mat: it does not wind from stone to stone as a crack does
        self.joint = (xs * PX - HALF).astype(np.float32)
        hold = 1.0 - ends(1.5)[:, 0][ys.astype(int)]
        self.draw(ys, xs, 8.0, (False, False))
        # Lays nothing. It draws the numbers of a sealing that is no longer there, so that all that is drawn after it stays in its place.
        nowhere = np.zeros((1, 1), np.float32)
        self.pour(ys, xs, 0.042, skip=rng.uniform(0.45, 0.80), hold=hold, onto=(nowhere, nowhere))
        self.seal_joint(ys, xs, hold)
        for _ in range(int(rng.integers(2, 5))):
            self.branch(ys[1000:-1000], xs[1000:-1000], 2.0, (0.2, 0.8))
        # thermal cracks across the road
        v = rng.uniform(4.0, 9.0)
        while v < 84.0:
            kind = rng.random()
            lean = rng.normal(0, 0.45)
            wide = rng.uniform(3.0, 8.0)
            band = rng.uniform(0.036, 0.075)
            if kind < 0.62:
                spans = [(-HALF, HALF)]
            elif kind < 0.80:                                          # two that miss each other at the middle
                spans = [(-HALF, rng.uniform(0.1, 0.9)), (rng.uniform(-0.9, -0.1), HALF)]
            else:                                                      # one lane only
                spans = [(-HALF, rng.uniform(-0.3, 0.6))] if rng.random() < 0.5 else [(rng.uniform(-0.6, 0.3), HALF)]
            shift = 0.0
            for x0, x1 in spans:
                ys, xs = self.across(v + shift, x0, x1, lean)
                self.draw(ys, xs, wide, (x0 > -HALF, x1 < HALF))
                sealed = rng.random() < 0.78
                if sealed:
                    self.pour(ys, xs, band, skip=rng.choice((0.0, 0.0, 0.05, 0.14)))
                if rng.random() < 0.30:                                 # doubled: a second crack a hand or two away
                    off = rng.choice((-1, 1)) * rng.uniform(0.10, 0.32)
                    a, b = (rng.uniform(x0, x0 + (x1 - x0) * 0.5), rng.uniform(x0 + (x1 - x0) * 0.6, x1))
                    y2, x2 = self.across(v + shift + off, a, b, lean, 0.05)
                    self.draw(y2, x2, wide * 0.6)
                    if sealed and rng.random() < 0.7:
                        self.pour(y2, x2, band * 0.85)
                for _ in range(int(rng.integers(1, 5))):
                    self.branch(ys, xs, wide * rng.uniform(0.3, 0.6))
                shift = rng.choice((-1, 1)) * rng.uniform(0.15, 0.6)
            v += rng.uniform(7.0, 15.0) if rng.random() < 0.8 else rng.uniform(3.0, 6.0)
        # cracks along the wheel paths, some of them sealed
        for _ in range(int(rng.integers(3, 6))):
            side, wheel = rng.choice((-1, 1)), rng.choice(WHEELS)
            v0 = rng.uniform(4, 70)
            v1 = min(v0 + rng.uniform(3, 16), 84)
            ys, xs = self.along(side * (wheel + rng.normal(0, 0.25)), v0, v1, 0.07)
            xs = lerp(xs, smooth_line(xs, metres(1.2)), 0.55)                              # a wheel's crack runs with the wheel; its bends of a pace or two were the line of a pen
            self.draw(ys, xs, rng.uniform(2, 5))
            if rng.random() < 0.45:
                self.pour(ys, xs, rng.uniform(0.035, 0.06), skip=0.15)
            for _ in range(int(rng.integers(1, 4))):
                self.branch(ys, xs, 2.0, (0.2, 0.9))
        # hairlines
        for _ in range(int(rng.integers(12, 20))):
            x, v0 = rng.uniform(-4.9, 4.9), rng.uniform(4, 82)
            if rng.random() < 0.5:
                ys, xs = self.along(x, v0, v0 + rng.uniform(0.6, 3.0), 0.05, 1.5)
            else:
                ys, xs = self.across(v0, max(x - rng.uniform(0.3, 1.4), -HALF), min(x + rng.uniform(0.3, 1.4), HALF), rng.normal(0, 3.0), 0.05)
            self.draw(ys, xs, rng.uniform(1.0, 2.6))
        # an old block-cracked place, hairlines only
        for _ in range(int(rng.integers(1, 3))):
            across, along = rng.uniform(2.0, 3.6), rng.uniform(4.0, 9.0)
            x, v0 = rng.uniform(-3.4, 3.4), rng.uniform(8, 80)
            if self.free(x - across / 2, x + across / 2, v0 - along / 2, v0 + along / 2):
                self.fatigue(x, v0, across, along, 0.36, 1.8, pop=0.0, strong=0.35)
                self.taken.pop()
        # mended places: two or three are looked for, one is laid, a sawn field in every other section and a filled hole in the rest, now and then a second small hole at another of them
        places = []
        for i in range(int(rng.integers(2, 4))):
            for _ in range(30):
                across, along = rng.uniform(0.9, 2.6), rng.uniform(1.4, 6.5)
                x, v0 = rng.choice((-1, 1)) * rng.uniform(1.2, 4.2), rng.uniform(6, 82)
                if abs(x) + across / 2 < 4.9 and abs(x) - across / 2 > 0.25 and v0 - along / 2 > 4 and v0 + along / 2 < 84 and self.free(x - across / 2, x + across / 2, v0 - along / 2, v0 + along / 2, 2.0):
                    rng.choice(4)                                                        # the tone it once had
                    self.spent(x, v0, across, along, rng.random() < 0.6)
                    places.append((x, v0, across, along))
                    break
        self.mend(places)
        # fatigue near the edge, where the wheels run and the base is wet
        for _ in range(int(rng.integers(2, 4))):
            for _ in range(30):
                side = rng.choice((-1, 1))
                across, along = rng.uniform(0.8, 1.5), rng.uniform(1.8, 6.0)
                x, v0 = side * (HALF - 0.05 - across / 2 if rng.random() < 0.6 else rng.uniform(3.2, 4.3)), rng.uniform(6, 82)
                if v0 - along / 2 > 4 and v0 + along / 2 < 84 and self.free(x - across / 2, x + across / 2, v0 - along / 2, v0 + along / 2, 1.0):
                    self.fatigue(x, v0, across, along, rng.uniform(0.09, 0.15), rng.uniform(6.0, 9.0))
                    break
        # cracks along the edge
        for side in (-1, 1):
            for _ in range(int(rng.integers(1, 3))):
                v0 = rng.uniform(4, 74)
                ys, xs = self.along(side * rng.uniform(4.95, 5.25), v0, min(v0 + rng.uniform(3, 12), 84), 0.05, 2.0)
                self.draw(ys, xs, rng.uniform(3, 6))
                for _ in range(int(rng.integers(2, 6))):
                    self.branch(ys, xs, 3.0, (0.15, 0.5))
        self.shoulders()
        inside = self.edge()
        self.compose(inside)

    def compose(self, inside):
        """Everything put together, a stretch of rows at a time (the whole section at once took eight gigabytes)."""
        rng = self.rng
        whole = (H, W)
        fade_all = ends()
        ax = np.abs(x_m)[None, :]
        lane = np.exp(-((ax - LANE) / 0.30) ** 2)
        for _ in range(int(rng.integers(150, 260))):                                      # drips under the engines, blots
            r, v0 = rng.uniform(0.004, 0.022) * (2.2 if rng.random() < 0.05 else 1.0), rng.uniform(1, 87)
            x = rng.choice((-1, 1)) * (LANE + rng.normal(0, 0.16)) if rng.random() < 0.75 else rng.uniform(-5, 5)
            self.blot(self.shade, x, v0, r, rng.uniform(0.35, 0.75))
        for _ in range(int(rng.integers(1, 3))):                                          # tyres locked years ago
            self.skid(self.shade)
        beside_all = np.clip(blur(self.open, metres(0.05)) * 5.0, 0, 1)
        # along the road only
        line = dict(joint=noise1(rng, H, metres(7), 3), worn_l=noise1(rng, H, metres(7), 3), worn_m=noise1(rng, H, metres(7), 3), worn_r=noise1(rng, H, metres(7), 3), rim_l=noise1(rng, H, metres(1.6), 4), rim_r=noise1(rng, H, metres(1.6), 4), wander=noise1(rng, H, metres(14), 2), left=noise1(rng, H, metres(11), 2), right=noise1(rng, H, metres(11), 2), oil=noise1(rng, H, metres(6), 3),
                    bank_l=noise1(rng, H, metres(3.0), 3), bank_r=noise1(rng, H, metres(3.0), 3), cross_l=noise1(rng, H, metres(9), 2), cross_m=noise1(rng, H, metres(9), 2), cross_r=noise1(rng, H, metres(9), 2))
        lean = 1.0 + 0.030 * float(rng.choice((-1, 1))) * (x_m > 0)[None, :]
        # over the whole of it
        n = dict(joint=Noise(rng, whole, (metres(0.30), metres(0.035)), 3, 0.7), flakes=Noise(rng, whole, (metres(0.030), metres(0.15)), 2, 0.6), crumbs=Noise(rng, whole, metres(0.055), 3, 0.6), streak=Noise(rng, whole, (metres(3.2), metres(0.05)), 3, 0.6), bleed_a=Noise(rng, whole, (metres(4.5), metres(0.30))), bleed_b=Noise(rng, whole, (metres(0.8), metres(0.10)), 3), bleed_c=Noise(rng, whole, 3.0),
                 tone_a=Noise(rng, whole, (metres(16), metres(5))), tone_b=Noise(rng, whole, metres(2.2), 3), lips=Noise(rng, whole, 5.0), filled=Noise(rng, whole, metres(2.0)), lip=Noise(rng, whole, metres(0.6), 3),
                 drift=Noise(rng, whole, (metres(2.4), metres(0.35)), 4, 0.55), dusty_a=Noise(rng, whole, metres(0.7), 4), dusty_b=Noise(rng, whole, 3.0), tar=Noise(rng, whole, 2.6), soil=Noise(rng, whole, metres(1.5), 3),
                 paint_a=Noise(rng, whole, (metres(1.8), metres(0.5)), 4, 0.6), paint_b=Noise(rng, whole, 5.0, 2), paint_c=Noise(rng, whole, 3.0))
        stones = self.stones()
        own = self.own
        line.update(band_l=noise1(own, H, metres(5.0), 3), band_r=noise1(own, H, metres(5.0), 3), band=noise1(own, H, metres(11.0), 2), broke_l=noise1(own, H, metres(0.40), 4, 0.6), broke_r=noise1(own, H, metres(0.40), 4, 0.6),
                    scour_l=noise1(own, H, metres(2.6), 3, 0.6), scour_r=noise1(own, H, metres(2.6), 3, 0.6))
        del n["flakes"]                                       # no longer used: it is made above for the numbers it draws, on which the noises after it hang
        # The lip comes and goes: over half of the length the gravel lies flush with the asphalt, over a tenth the edge has crumbled to a band of rubble.
        lip = self.lip
        line.update(lip_l=noise1(lip, H, metres(5.0), 4, 0.55), lip_r=noise1(lip, H, metres(5.0), 4, 0.55))
        breaks = {side: np.quantile(line[side], (0.50, 0.62, 0.88, 0.93)) for side in ("lip_l", "lip_r")}
        n.update(rubble=Noise(lip, whole, metres(0.10), 3, 0.6))
        n.update(teeth=Noise(own, whole, (metres(0.045), metres(0.22)), 2, 0.6), chips=Noise(own, whole, (metres(0.20), metres(0.10)), 5, 0.68), crumble=Noise(own, whole, metres(0.030), 2, 0.6))
        old = self.old
        for name, side in (("l", -1), ("r", 1)):
            line.update({f"seam_{name}": self.seams[side], f"tone_{name}": noise1(old, H, metres(12.0), 3), f"spill_{name}": noise1(old, H, metres(6.0), 4, 0.55), f"rot_{name}": noise1(old, H, metres(4.0), 3), f"moss_{name}": noise1(old, H, metres(5.0), 3)})
        n.update(old_a=Noise(old, whole, (metres(3.0), metres(0.60)), 3), old_b=Noise(old, whole, metres(0.32), 4, 0.6), silt=Noise(old, whole, (metres(1.6), metres(0.40)), 4, 0.6), tufts=Noise(old, whole, metres(0.22), 3, 0.6))
        half = (H // 2, W // 2)
        self.colour, self.cover, self.data = np.empty((*half, 3), np.float32), np.empty(half, np.float32), np.empty((*half, 4), np.float32)
        step = 2048
        pool = ThreadPoolExecutor(8)
        for r0 in range(0, H, step):
            rows = slice(r0, r0 + step)
            here = dict(zip(n, pool.map(lambda field: field[rows], n.values())))
            to = slice(r0 // 2, (r0 + step) // 2)
            grain, tone, warm, opened, tar_m, old_m, new, bare, lips_f, crack_mm, level, in_m, beside, fade = (
                f[rows] for f in (self.grain, self.tone, self.warm, self.open, self.tar, self.old_tar, self.new, self.bare, self.lips, self.crack, self.level, inside, beside_all, fade_all))
            along = {k: v[rows][:, None] for k, v in line.items()}
            left = x_m[None, :] < 0
            old = {k: np.where(left, along[k + "_l"], along[k + "_r"]) for k in ("seam", "tone", "spill", "rot", "moss")}
            off_mat = ax - old["seam"]                                                    # metres outside the joint
            outer = smoothstep(-0.005, 0.005, off_mat)
            # wheel paths: a little darker and smoother, not everywhere alike; now and then the bitumen has bled up in them
            wheel = sum(np.exp(-((ax - w - 0.06 * along["wander"] * fade) / 0.27) ** 2) for w in WHEELS)
            wheel = np.clip(wheel * (1.0 + 0.30 * fade * np.where(x_m[None, :] < 0, along["left"], along["right"])), 0, 1.5)
            streak = here["streak"]
            bleed = here["bleed_a"] + 0.55 * here["bleed_b"] + 0.60 * here["bleed_c"]
            bleed = smoothstep(1.55, 1.68, bleed + 0.55 * wheel - 0.15) * fade * np.clip(wheel, 0, 1)
            oil = lane * (0.75 + 0.35 * fade * along["oil"])
            shade = self.shade[rows] * tone ** 0.75
            shade *= 1.0 - 0.115 * wheel + 0.028 * streak * np.clip(wheel + 0.25, 0, 1) - 0.065 * oil
            shade *= 1.0 + fade * (0.045 * here["tone_a"] + 0.03 * here["tone_b"])
            shade *= lerp(1.0, lean, fade)
            shade *= lerp(1.0, 0.88, bleed)
            # bitumen worked up out of the centre joint: a dark band a foot or more wide all along it, torn at its rims, never quite gone; the ridge of the joint itself is worn paler
            off = x_m[None, :] - self.joint[rows][:, None]
            reach = 0.19 + fade * 0.060 * np.clip(np.where(off < 0, along["band_l"], along["band_r"]), -1.8, 2.2)
            worked = smoothstep(-0.045, 0.045, reach + 0.045 * here["crumbs"] + 0.050 * here["teeth"] - np.abs(off))
            worked *= (0.62 + 0.38 * smoothstep(-0.9, 0.7, here["joint"])) * (0.80 + 0.20 * fade * np.clip(along["band"], -1.6, 1.0)) * (1.0 - 0.45 * np.exp(-(off / 0.030) ** 2))
            shade *= 1.0 - 0.52 * worked * np.clip(1.45 - 0.50 * grain, 0.4, 1.2)
            # The old asphalt of the shoulder is darker, blotched and coarser: rain has washed the fines from between its stones. The new mat's edge has ravelled a little.
            shade *= lerp(1.0, (0.76 + fade * (0.060 * old["tone"] + 0.050 * here["old_a"] + 0.045 * here["old_b"])) * np.clip(grain, 0.35, 2.4) ** 0.30, outer)
            shade *= 1.0 - 0.16 * smoothstep(-0.075, -0.005, off_mat + 0.020 * here["crumbs"]) * (1.0 - outer)
            # the cracks: dirt beside them, the paler broken lips, the dark inside
            shade *= 1.0 - 0.10 * beside
            shade *= 1.0 + 0.22 * lips_f * smoothstep(-0.4, 1.2, here["lips"]) * (1.0 - new * 0.5)
            filled = smoothstep(0.5, 1.2, here["filled"])                                # blown sand has closed some
            cover_tar = np.clip(tar_m / PX + 0.5, 0, 1)
            crack = np.clip(opened, 0, 1) * (1.0 - 0.85 * cover_tar)
            depth = crack_mm * (1.0 - 0.80 * smoothstep(-0.004, 0.006, tar_m))
            # the edge: freshly broken bitumen under the lip, then gravel
            rim = 0.045 + 0.075 * np.clip(np.where(x_m[None, :] < 0, along["rim_l"], along["rim_r"]) * fade + 0.2, 0, 2.0)      # a hand's breadth of dark, ravelled stones
            there, rubble = (np.where(x_m[None, :] < 0, *(smoothstep(breaks[side][i], breaks[side][i + 1], along[side]) * fade for side in ("lip_l", "lip_r"))) for i in (0, 2))
            lip = smoothstep(rim, 0.25 * rim, in_m + 0.35 * rim * here["lip"]) * (0.55 + 0.45 * smoothstep(-0.6, 0.8, here["crumbs"])) * lerp(0.45, 1.0, there)
            shade *= 1.0 - 0.52 * lip
            gone = smoothstep(0.006, -0.006, in_m)
            # the break itself, where there is one: two to six centimetres of black, crumbling bitumen, on which no dust stays; in the rubble a hand's breadth and more, in lumps
            broke = 0.034 + 0.014 * np.clip(np.where(x_m[None, :] < 0, along["broke_l"], along["broke_r"]), -1.6, 2.2) + 0.010 * here["crumble"]
            broke = lerp(-0.014, broke, there) + rubble * (0.095 + 0.050 * here["rubble"])
            broke = smoothstep(broke + 0.006, broke - 0.006, in_m) * (1.0 - gone)
            # sand and grit: thick at the edge, a haze to sixty centimetres, in the hollows first, never in the wheel paths
            drift = here["drift"]
            reach = np.maximum(in_m, 0.0)
            banks = smoothstep(-0.6, 1.5, np.where(x_m[None, :] < 0, along["bank_l"], along["bank_r"]) * fade)
            dense = (0.85 * np.exp(-reach / 0.07) + 0.50 * banks * np.exp(-reach / 0.22) + 0.05) * (1.0 + 0.50 * drift * fade)
            dense += 0.10 * beside * filled + 0.05 * np.exp(-(x_m[None, :] / 0.35) ** 2) * (1 + drift)
            dense *= 1.0 - 0.75 * np.clip(wheel, 0, 1)
            # Nothing sweeps the shoulder: dust lies on it in flats and tongues, thickest along the joint's little step and towards the rim.
            silt = 0.17 + fade * (0.13 * here["silt"] + 0.07 * old["spill"]) + 0.16 * np.exp(-np.maximum(off_mat, 0.0) / 0.07) + 0.16 * np.exp(-reach / 0.25)
            dense += outer * np.maximum(silt, 0.0)
            hollow = np.clip(1.25 - grain, -0.6, 0.8)
            sand = smoothstep(0.40, 0.95, dense + 0.35 * hollow * (dense > 0.08))
            sand = np.maximum(sand, 0.16 * smoothstep(0.02, 0.30, dense)) * (1.0 - 0.9 * broke)
            # lumps of the broken asphalt lying in the gravel beside it
            lumps = gone * smoothstep(1.15, 1.45, here["crumbs"] + 0.9 * rubble - np.maximum(-in_m, 0.0) / lerp(0.10, 0.22, rubble)) * fade
            # The gravel's cover rises over the first hand's breadth outside the break: the shader lays its tallest stones first and keeps what is left between them in the break's shade.
            # Where there is no lip there is no shade either, and single stones have rolled up over the rim.
            foot = np.maximum(-in_m, 0.0) + 0.010 * here["crumble"] + 0.08 * (1.0 - there)
            cover = np.maximum(sand * 0.60, gone * (0.70 + 0.30 * smoothstep(0.0, 0.075, foot)) * (1.0 - 0.75 * lumps))
            cover = np.maximum(cover, (1.0 - gone) * (1.0 - there) * 0.70 * smoothstep(0.16, 0.0, in_m + 0.05 * here["rubble"]) * smoothstep(0.0, 0.05, in_m + 0.03))
            # and tongues of it, single stones at their tips, up to half a metre in; never over the joint.
            tongue = 0.05 + 0.50 * smoothstep(0.2, 1.9, (old["spill"] + 0.45 * here["silt"]) * fade)
            cover = np.maximum(cover, (1.0 - gone) * (1.0 - 0.8 * broke) * 0.72 * smoothstep(tongue, 0.0, in_m + 0.045 * here["rubble"]) * smoothstep(0.02, 0.14, off_mat))
            # colour
            warm = 1.0 + 0.30 * (warm - 1.0)
            base = ASPHALT[None, None, :] * (np.clip(grain, 0.3, 2.6) ** GRAIN * shade)[..., None]
            base[..., 0] *= warm
            base[..., 2] /= warm
            crack_colour = lerp(BITUMEN * 0.8, DUST * 0.26, (filled * 0.7)[..., None])
            # Moss and small weeds in the shoulder's cracks, by stretches, with a stain about them; and where the rim is eaten away or overgrown, the dark of what has rotted there.
            grown = outer * smoothstep(0.1, 1.2, (old["moss"] + 0.5 * here["tufts"]) * fade)
            crack_colour = lerp(crack_colour, MOSS * np.clip(grain, 0.5, 1.6)[..., None], (0.85 * grown)[..., None])
            base = lerp(base, MOSS * np.clip(grain, 0.5, 1.6)[..., None], (0.30 * grown * beside)[..., None])
            rot = outer * smoothstep(0.25, 1.35, (0.8 * old["rot"] + 0.75 * here["tufts"]) * fade) * smoothstep(0.42, 0.02, in_m) * (1.0 - gone)
            base = lerp(base, ROT * np.clip(grain, 0.4, 2.0)[..., None], (0.62 * rot)[..., None])
            base = lerp(base, crack_colour, (crack * 0.94)[..., None])
            base = lerp(base, (BITUMEN * 2.2 + 0.25 * SOIL) * np.clip(grain, 0.5, 2.0)[..., None], (bare * 0.85)[..., None])
            dusty = np.clip(0.28 + 0.16 * here["dusty_a"] + 0.30 * np.clip(wheel, 0, 1) + 0.10 * here["dusty_b"], 0.0, 0.8)
            tar = TAR[None, None, :] * (0.92 + 0.10 * here["tar"])[..., None]
            tar = lerp(tar * np.clip(grain, 0.6, 1.6)[..., None] ** 0.22, base * 0.62, (dusty * 0.45)[..., None]) + DUST[None, None, :] * (0.05 * dusty)[..., None]      # thin: the stones' tops stand through it
            base = lerp(base, tar, cover_tar[..., None])
            loose = DUST[None, None, :] * (np.clip(grain, 0.45, 1.9) ** 0.8)[..., None]
            broken = lerp(VERGE, SOIL, 0.35 * smoothstep(-0.2, 1.0, here["soil"])[..., None]) * np.clip(grain, 0.4, 2.0)[..., None]
            base = lerp(base, loose, (sand * 0.80 * (1.0 - 0.6 * rot))[..., None])
            broken = lerp(broken, BITUMEN * 2.4 * np.clip(grain, 0.5, 1.8)[..., None], lumps[..., None])
            broken = lerp(BITUMEN * np.clip(grain, 0.4, 1.6)[..., None], broken, smoothstep(0.015, 0.070, foot)[..., None])
            base = lerp(base, BITUMEN * (np.clip(1.6 * grain - 0.5, 0.35, 2.2) * (1.0 + rubble * np.clip(0.9 * here["crumbs"], -0.4, 1.8)))[..., None], broke[..., None])
            base = lerp(base, broken, gone[..., None])
            self.grit(base, r0, stones)
            # height; what is broad stays above -CRACK_OPEN
            mm = np.clip(level, -2.2, 3.0) - 0.8 * np.clip(wheel, 0, 1) + 0.9 * np.clip(grain - 1.0, -0.6, 0.8)
            mm += np.clip(tar_m / 0.012, 0, 1) * 1.6
            # Rubble lies in lumps with a gap here and there: all of it as deep as a crack, the shader filled it with one flat black.
            sunk = lerp(3.0 + 5.0 * np.clip(1.3 - grain, 0, 1), 1.5 + 5.5 * smoothstep(0.35, 0.90, 1.2 - grain + 0.30 * here["crumble"]), rubble)
            mm -= depth + 7.0 * bare + 3.0 * lip * np.clip(1.2 - grain, 0, 1) + broke * sunk
            mm = lerp(mm, np.float32(-15.0) + 3.0 * (grain - 1.0) + 13.0 * lumps, gone)
            mm += 1.2 * sand * (1 - gone)
            mm -= 1.5 * outer * (1.0 - gone)                                              # the new mat lies higher; more than this and the shader opens the whole shoulder as a crack
            # roughness
            rough = 0.91 - 0.07 * np.clip(wheel, 0, 1) - 0.26 * bleed - 0.05 * oil - 0.04 * new
            rough = lerp(rough, 0.40 + 0.34 * dusty + 0.05 * streak, cover_tar)
            rough = lerp(rough, 0.96, np.maximum(cover, crack))
            # what is left of the paint
            worn = np.where(x_m[None, :] < -2.0, along["worn_l"], np.where(x_m[None, :] > 2.0, along["worn_r"], along["worn_m"]))
            paint = 0.80 + fade * (0.12 * np.clip(worn, -1.8, 1.6) + 0.06 * here["paint_a"]) + 0.17 * here["chips"] + 0.05 * here["paint_b"] - 0.10 * (grain - 1.0)
            # The edge lines go from outside, where the shoulder's grit scours them.
            scour = 0.05 + 0.10 * np.clip(np.where(x_m[None, :] < 0, along["scour_l"], along["scour_r"]) * fade, -0.5, 1.7)
            paint -= scour * smoothstep(LINE - 0.045, LINE + 0.060, ax)
            for at, crossing in ((-LINE, "cross_l"), (0.0, "cross_m"), (LINE, "cross_r")):  # where drivers cut across a line
                paint -= 0.30 * smoothstep(0.7, 1.6, along[crossing]) * fade * np.exp(-((x_m - at) / 0.35) ** 2)[None, :]
            paint -= 0.9 * smoothstep(0.15, 0.6, opened) + 0.30 * lips_f * smoothstep(-0.5, 0.8, here["paint_c"])
            before = np.clip(old_m / PX + 0.5, 0, 1)
            paint = paint * (1.0 - cover_tar * (1.0 - before)) * (1.0 - 0.9 * new * (self.shade[rows] < 0.9)) - 0.22 * before
            paint = np.minimum(np.minimum(paint, smoothstep(0.0, 0.05, in_m)), 1.0 - broke)
            self.colour[to], self.cover[to] = halve(base), halve(cover)
            for i, a in enumerate((rough, (mm - HEIGHT_LOW) / (HEIGHT_HIGH - HEIGHT_LOW), 0.5 + 0.5 * np.clip(tar_m / TAR_REACH, -1, 1), np.clip(paint, 0, 1))):
                self.data[to, :, i] = halve(a)

    def blot(self, shade, x, v, r, keep):
        r0, r1 = int(max(metres(v - 3 * r), 0)), int(min(metres(v + 3 * r) + 2, H))
        c0, c1 = int(max(metres(x + HALF - 3 * r), 0)), int(min(metres(x + HALF + 3 * r) + 2, W))
        if r0 >= r1 or c0 >= c1:
            return
        d = np.hypot((v_m[r0:r1][:, None] - v) * self.rng.uniform(0.7, 1.0), x_m[c0:c1][None, :] - x) / r
        d = d + 0.25 * self.rng.standard_normal(d.shape).astype(np.float32) * 0.4
        shade[r0:r1, c0:c1] *= lerp(1.0, keep, smoothstep(1.25, 0.6, d))

    def skid(self, shade):
        """Two tyres' marks: rubber on the stones' tops, in the tread's ribs, fading in and out."""
        rng = self.rng
        length = rng.uniform(5, 20)
        v0 = rng.uniform(5, 83 - length)
        side = rng.choice((-1, 1))
        n0, n1 = int(metres(v0)), int(metres(v0 + length))
        t = np.linspace(0, 1, n1 - n0, dtype=np.float32)
        course = side * LANE + rng.normal(0, 0.35) + rng.normal(0, 0.55) * t ** 2 + 0.03 * noise1(rng, n1 - n0, metres(5), 1)
        dark = rng.uniform(0.07, 0.20)
        for tyre in (-0.76, 0.76):
            centre = (course + tyre)[:, None]
            rows = slice(n0, n1)
            c0 = int(max(metres(float(centre.min()) + HALF - 0.2), 0))
            c1 = int(min(metres(float(centre.max()) + HALF + 0.2), W))
            if c1 <= c0:
                continue
            d = x_m[c0:c1][None, :] - centre
            ribs = 0.75 + 0.25 * np.cos(d / 0.030 * 2 * math.pi)
            along = smoothstep(0.0, rng.uniform(0.15, 0.5), t) * smoothstep(1.0, rng.uniform(0.75, 0.97), t)
            along = along * np.clip(0.75 + 0.35 * noise1(rng, n1 - n0, metres(1.2), 4), 0, 1.2)
            mark = smoothstep(0.100, 0.082, np.abs(d)) * ribs * along[:, None] * np.clip(0.35 + 0.65 * self.grain[rows, c0:c1], 0, 1.3)
            mark *= rng.uniform(0.6, 1.0)
            shade[rows, c0:c1] *= 1.0 - np.clip(dark * mark, 0, 0.7)

    def stones(self):
        """Single stones off the shoulder, thick at the edge and one here and there in the lane: row, column, radius (pixels), colour."""
        rng = self.rng
        n = 26000
        side = rng.choice((-1, 1), n)
        away = np.where(rng.random(n) < 0.86, rng.exponential(0.16, n), rng.uniform(0, 5.3, n))
        x = side * (HALF - 0.03 - away)
        v = rng.uniform(0, 88, n)
        in_wheel = np.min(np.abs(np.abs(x)[:, None] - np.array(WHEELS)[None, :]), 1) < 0.35
        keep = (np.abs(x) < HALF) & (away < 5.4) & (rng.random(n) < np.where(in_wheel, 0.25, 1.0))
        size = np.minimum(0.0035 * rng.pareto(2.6, n) + 0.0035, 0.016) / PX
        tint = CINDER[rng.integers(0, len(CINDER), n)] * rng.uniform(0.75, 1.5, (n, 1)).astype(np.float32)
        return metres(v[keep]), metres(x[keep] + HALF), size[keep], tint[keep].astype(np.float32)

    def grit(self, colour, r0, stones):
        ys, xs, size, tint = stones
        h, w = colour.shape[:2]
        for i in np.flatnonzero((ys > r0 - 6) & (ys < r0 + h + 6)):
            y, x, r = ys[i] - r0, xs[i], size[i]
            a0, a1, c0, c1 = max(int(y - r - 1), 0), min(int(y + r + 2), h), max(int(x - r - 1), 0), min(int(x + r + 2), w)
            if a0 >= a1 or c0 >= c1:
                continue
            d = np.hypot(np.arange(a0, a1)[:, None] + 0.5 - y, np.arange(c0, c1)[None, :] + 0.5 - x)
            a = (np.clip(r - d + 0.5, 0, 1)[..., None] * min(1.0, r * 1.6)).astype(np.float32)
            colour[a0:a1, c0:c1] = colour[a0:a1, c0:c1] * (1 - a) + tint[i] * a

    def write(self):
        rng = np.random.default_rng(self.k)
        cover = np.rint(np.clip(self.cover, 0, 1) * 255).astype(np.uint8)
        save(os.path.join(OUT, f"T_Road_Section{self.k}_Color.png"), np.dstack([to_srgb8(self.colour, rng), cover]))
        save(os.path.join(OUT, f"T_Road_Section{self.k}_Data.png"), np.rint(np.clip(self.data, 0, 1) * 255).astype(np.uint8))
        print(f"  section {self.k}: mean albedo {self.colour.mean((0, 1)).round(3)}, middle of the lanes {self.colour[:, 200:300].mean((0, 1)).round(3)}; " + "; ".join(self.said))


def main():
    started = time.time()
    scan = Scan()
    print(f"scan ready, {time.time() - started:.0f} s")
    for k in [int(a) for a in sys.argv[1:]] or range(SECTIONS):
        section = Section(k, scan)
        section.build()
        section.write()
        print(f"  {time.time() - started:.0f} s", flush=True)
        del section


if __name__ == "__main__":
    main()
