"""What is left of the roadside's things when a car has gone through them: Import/World/Rural/parts/*.glb. Usage: python rural_parts.py [name ...]

The makers of the whole things (rural_fences.py, rural_small.py, steel_signs.py) make the pieces too, so that wood, wire, zinc and paint are the
same. A timber is torn here: its surface stays the one its maker gave it, its inside comes apart along the grain into bundles of fibres, each
broken at a height and a slant of its own, and the fresh wood has a texture of its own (W_Rural_Fresh).

A piece's frame: metres, its origin in the middle of its mass, x along it, y the thinnest way through it: a piece lies in its file as it comes to
rest on level ground. The manifest says under "stood" where it was in the whole thing, in Unreal's axes and centimetres (x, y, z and a quaternion:
an FTransform in the whole mesh's own space), and under "kg" what it weighs. What stays in the ground or lies where it stood (the stubs, the
gates' posts, the loose wire, the flattened markers) is made in place: y up, its origin on the ground."""
import json
import os
import sys

import numpy as np
from scipy import ndimage
from scipy.spatial import ConvexHull, Delaunay, Voronoi
from scipy.spatial.transform import Rotation

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rural_fences as fences
import rural_lib as lib
import rural_small as small
import rural_textures as textures
import steel_kit as kit
import steel_signs as signs
from rural_lib import MATERIALS, ROOT, TAU, Mesh, grid_faces, matrix, mix, noise, rotation, smooth, unit, write_glb

OUT = os.path.join(ROOT, "parts")
FRESH, WOOD, BARK, RUST = "W_Rural_Fresh", "W_Rural_Wood", "W_Rural_Bark", "W_Rural_Rust"
MATERIALS[FRESH] = dict(set="fresh", tile=(0.20, 0.40))      # torn wood, its fibres along v


# ---- torn wood's texture ---------------------------------------------------------------------------------------------------

def fresh(n=1024, seed=61):
    """Torn wood: fibres along v and slivers lifted off them, each in its own shadow. 0.20 m across, 0.40 m along the grain."""
    rng = np.random.default_rng(seed)
    size = (n, n)
    # The ground: fibres a third of a millimetre wide, wood that is denser and darker where a summer ended.
    fine = textures.field(size, (2.5, 210), seed, 4, 0.75)
    broad = textures.field(size, (1.2, 26), seed + 1, 4, 0.6)
    h = 0.35 * fine + 0.30 * broad
    tone = 0.10 * fine + 0.10 * broad
    hue = textures.field(size, (1.0, 7), seed + 2, 3, 0.5)
    # Slivers lifted off: long lenses, each a little higher towards its loose end, where it breaks off with a shadow.
    for k in range(5200):
        length = int(np.exp(rng.uniform(np.log(40), np.log(520))))
        width = max(3, int(length * rng.uniform(0.012, 0.05)))
        cy, cx = rng.integers(n), rng.integers(n)
        v = np.linspace(0, 1, length)
        half = 0.5 * width * np.clip(np.sin(np.pi * v ** rng.uniform(0.6, 1.8)), 0, 1) ** 0.7
        drift = np.cumsum(rng.normal(0, 0.05, length)); drift -= drift.mean()
        x = np.arange(-width, width + 1)
        X = x[None] - drift[:, None]
        inside = np.abs(X) < half[:, None]
        rise = (v if rng.random() < 0.5 else 1 - v)[:, None]
        lift = rng.uniform(0.25, 1.0) * (0.25 + 0.75 * rise ** 1.5) * np.clip(1 - (X / np.maximum(half[:, None], 0.5)) ** 2, 0, 1) ** 0.35
        rows, cols = (np.arange(length) + cy) % n, (x + cx) % n
        g = np.ix_(rows, cols)
        base = h[g]
        new = base * 0.35 + lift * 1.1 + rng.uniform(-0.15, 0.25)
        take = inside & (new > base)
        h[g] = np.where(take, new, base)
        tone[g] = np.where(take, tone[g] * 0.45 + rng.normal(0.02, 0.10) + 0.05 * fine[g], tone[g])
        hue[g] = np.where(take, hue[g] * 0.5 + rng.normal(0, 0.45), hue[g])
    low = textures.blurred(h, 5.0)
    hollow = np.clip((low - h) * 1.1, 0, 1)
    pale, straw, pink = np.array([0.72, 0.58, 0.385]), np.array([0.63, 0.46, 0.265]), np.array([0.50, 0.325, 0.205])
    k = np.clip(0.5 + 0.75 * hue, 0, 1)[..., None]
    col = np.where(k < 0.6, mix(pale, straw, k / 0.6), mix(straw, pink, (k - 0.6) / 0.4))
    late = smooth(0.30, 0.75, textures.field(size, (0.8, 60), seed + 4, 3, 0.6))[..., None]
    col = col * (1 - late * np.array([0.10, 0.17, 0.24]))
    col = col * (1 + 1.15 * tone)[..., None] * (1 - 0.62 * hollow[..., None] * np.array([0.85, 1.0, 1.1]))
    col = np.clip(col, 0.03, 0.88)
    nrm = textures.normal_from(ndimage.gaussian_filter(h, 0.7, mode="wrap"), 1.25)
    ao = np.clip(1 - 0.8 * hollow, 0.35, 1)
    rough = np.clip(0.80 + 0.06 * fine - 0.05 * tone, 0.6, 0.95)
    return col, nrm, np.stack([ao, rough, 0 * rough], -1)


# ---- a timber's inside -----------------------------------------------------------------------------------------------------

class Stem:
    """A timber's surface as the grid its maker laid (rows along the grain, columns round it, the last column over the first), and its inside:
    a place is a row's height s along the grain and a point of the section at `at`, which the grain carries along to every other row."""

    def __init__(self, block, at):
        cols = int(block["f"][0].max()) - 1                    # grid_faces: the first triangle ends at the second row's second column
        self.p, self.n, self.uv, self.c = (block[k].reshape(-1, cols, block[k].shape[1]) for k in ("p", "n", "uv", "c"))
        self.material, self.tag = block["m"], block["tag"]
        self.heart = self.p[:, :-1].mean(1)
        self.s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(self.heart, axis=0), axis=1))])
        self.length = self.s[-1]
        row = int(np.clip(np.searchsorted(self.s, at), 1, len(self.s) - 1))
        self.along = unit(self.heart[row] - self.heart[row - 1])
        first = self.p[row, 0] - self.heart[row]
        self.side = unit(first - self.along * (first @ self.along))
        self.up = np.cross(self.along, self.side)
        for i in range(len(self.p)):
            self._ordered(i)
        q, angle = self._section(row)
        self.angle = np.concatenate([angle, [angle[0] + TAU]])
        # The section as a convex outline: every column's point moved out onto the hull. A drying crack is so a crease of the outline, and
        # what lies inside follows it inwards as the surface does.
        hull = q[ConvexHull(q).vertices]
        d = np.stack([np.cos(angle), np.sin(angle)], 1) * (1, self.turn)
        a, b = hull, np.roll(hull, -1, 0)
        n = np.stack([(b - a)[:, 1], -(b - a)[:, 0]], 1)
        reach = (n * a).sum(1)[None] / np.maximum(d @ n.T, 1e-12)
        self.outline = d * reach.min(1)[:, None]
        near = np.abs(self.s - self.s[row]) < 0.35
        depth = np.linalg.norm(self.p[near, :-1] - self.heart[near][:, None], axis=2) / np.linalg.norm(self.outline, axis=1)
        self.cracks = unit(self.outline[depth.min(0) < 0.93])      # their directions from the heart

    def _section(self, row):
        q = self.p[row, :-1] - self.heart[row]
        q = np.stack([q @ self.side, q @ self.up], 1)
        angle = np.unwrap(np.arctan2(q[:, 1], q[:, 0]))
        self.turn = 1.0 if angle[-1] > angle[0] else -1.0
        return q, np.maximum.accumulate(angle * self.turn + np.arange(len(angle)) * 1e-5)

    def _ordered(self, row):
        """Puts a row's columns back into their order round the timber, in the block itself: a wandering crack has pushed some past their neighbours,
        which nobody sees on the whole timber, but a bundle of the inside would be turned inside out by it."""
        q, _ = self._section(row)
        radius, angle = np.linalg.norm(q, axis=1), np.unwrap(np.arctan2(q[:, 1], q[:, 0])) * self.turn
        k = np.arange(len(angle))
        good = np.minimum(np.maximum.accumulate(angle - 0.004 * k) + 0.004 * k, angle[0] + TAU - 0.004 * (len(k) - k))
        good = np.where(np.abs(good - angle) < 1e-9, angle, good)
        moved = np.cos(good)[:, None] * self.side + (np.sin(good) * self.turn)[:, None] * self.up
        was = np.cos(angle)[:, None] * self.side + (np.sin(angle) * self.turn)[:, None] * self.up
        self.p[row, :-1] += (moved - was) * radius[:, None]
        self.p[row, -1] = self.p[row, 0]

    def fan(self, q):
        """Points of the section as (column, share of it, share of the next): their place in the triangles from the heart to the outline."""
        a = np.arctan2(q[:, 1], q[:, 0]) * self.turn
        a = self.angle[0] + (a - self.angle[0]) % TAU
        j = np.clip(np.searchsorted(self.angle, a, side="right") - 1, 0, len(self.angle) - 2)
        v0, v1 = self.outline[j], self.outline[(j + 1) % len(self.outline)]
        det = v0[:, 0] * v1[:, 1] - v0[:, 1] * v1[:, 0]
        return j, (q[:, 0] * v1[:, 1] - q[:, 1] * v1[:, 0]) / det, (v0[:, 0] * q[:, 1] - v0[:, 1] * q[:, 0]) / det

    def _rows(self, s):
        i = np.clip(np.searchsorted(self.s, s, side="right") - 1, 0, len(self.s) - 2)
        return i, (s - self.s[i]) / (self.s[i + 1] - self.s[i])

    def at(self, s, fan):
        """The points at the heights s along the grain (beyond the timber's ends it goes on as it was)."""
        j, u, v = fan
        i, t = self._rows(np.asarray(s, float))
        t = t[:, None]
        heart = self.heart[i] * (1 - t) + self.heart[i + 1] * t
        one = lambda k: self.p[i, k] * (1 - t) + self.p[i + 1, k] * t - heart
        return heart + one(j) * u[:, None] + one(j + 1) * v[:, None]

    def surface(self, s, column):
        """Normal, texture coordinates and colour of the timber's surface at the heights s; column: which column of the grid, in fractions, and
        running on beyond the last one, so that the texture does not turn back at the seam."""
        i, t = self._rows(np.asarray(s, float))
        cols = self.p.shape[1] - 1
        j = np.floor(column + 1e-9).astype(int)
        t, w = np.clip(t, 0, 1)[:, None], (column - j)[:, None]
        round_, j = j // cols, j % cols
        n, uv, c = ((g[i, j] * (1 - t) + g[i + 1, j] * t) * (1 - w) + (g[i, j + 1] * (1 - t) + g[i + 1, j + 1] * t) * w for g in (self.n, self.uv, self.c))
        return n, uv + round_[:, None] * (self.uv[i, -1] - self.uv[i, 0]), c

    def height(self, p):
        """How far along the grain points of space are."""
        d = np.diff(self.heart, axis=0)
        best, out = np.full(len(p), np.inf), np.zeros(len(p))
        for a, e, s0, length in zip(self.heart[:-1], d, self.s, np.linalg.norm(d, axis=1)):
            t = (p - a) @ e / length ** 2
            near = np.linalg.norm(p - a - np.clip(t, 0, 1)[:, None] * e, axis=1)
            out = np.where(near < best, s0 + t * length, out)
            best = np.minimum(best, near)
        return out


def _clip(poly, outline):
    """A convex polygon within a convex outline (both counter-clockwise)."""
    for a, b in zip(outline, np.roll(outline, -1, 0)):
        if len(poly) == 0:
            return poly
        n = np.array([-(b - a)[1], (b - a)[0]])
        if n @ n < 1e-12:
            continue
        d = (poly - a) @ n
        out = []
        for i in range(len(poly)):
            p, q, dp, dq = poly[i], poly[(i + 1) % len(poly)], d[i], d[(i + 1) % len(poly)]
            if dp >= 0:
                out.append(p)
            if (dp > 0) != (dq > 0) and abs(dp - dq) > 1e-15 and dp * dq < 0:
                out.append(p + (q - p) * dp / (dp - dq))
        poly = np.array(out)
    if len(poly) < 3:
        return poly[:0]
    keep = np.linalg.norm(poly - np.roll(poly, 1, 0), axis=1) > 1e-6
    return poly[keep] if keep.sum() > 2 else poly[:0]


def bundles(stem, rng, across=0.0085, along=0.016, pith=(0.004, -0.003), step=0.0042):
    """The bundles of fibres a timber comes apart into: its section cut into pieces longer along the year rings than across them. pith: where the
    rings have their middle. Returns for each the sides of its outline: (points from corner to corner, whether they lie on the surface)."""
    outline = stem.outline if stem.turn > 0 else stem.outline[::-1]
    pith = np.asarray(pith, float)
    far = np.linalg.norm(outline - pith, axis=1).max() + 3 * along
    lo, hi = outline.min(0) - 3 * along, outline.max(0) + 3 * along
    seeds = []
    for r in np.arange(across * 0.45, far, across):
        n = max(1, int(round(TAU * r / along)))
        a = (np.arange(n) + rng.random()) / n * TAU + rng.normal(0, 0.24 / n * TAU / 1.6, n)
        seeds.append(pith + np.stack([np.cos(a), np.sin(a)], 1) * (r + rng.normal(0, 0.20 * across, n))[:, None])
    seeds = np.concatenate(seeds)
    seeds = seeds[((seeds > lo) & (seeds < hi)).all(1)]
    v = Voronoi(seeds)
    out = []
    for region in v.point_region:
        ids = v.regions[region]
        if not ids or -1 in ids:
            continue
        poly = v.vertices[ids]
        c = poly.mean(0)
        poly = poly[np.argsort(np.arctan2(*(poly - c).T[::-1]))]
        poly = _clip(poly, outline)
        if len(poly) == 0:
            continue
        sides = []
        for a, b in zip(poly, np.roll(poly, -1, 0)):
            _, u, w = stem.fan((a + b)[None] / 2)
            skin = u[0] + w[0] > 1 - 1e-6
            d = b - a
            # Where a crack opens, what is straight in the section is bent in the timber: every edge has a corner there.
            across = d[0] * stem.cracks[:, 1] - d[1] * stem.cracks[:, 0]
            t = (a[1] * stem.cracks[:, 0] - a[0] * stem.cracks[:, 1]) / np.where(np.abs(across) < 1e-12, 1e-12, across)
            pts = [0.0, 1.0, *t[(t > 1e-3) & (t < 1 - 1e-3) & (((a + t[:, None] * d) * stem.cracks).sum(1) > 0)]]
            length = np.linalg.norm(d)
            if skin:                                           # a corner of the grid has to be a corner of the piece
                t = (outline - a) @ d / length ** 2
                off = np.abs((outline - a) @ np.array([-d[1], d[0]])) / length
                pts += list(t[(off < 1e-7) & (t > 1e-3) & (t < 1 - 1e-3)])
            pts = np.unique(np.round(pts, 9))
            pts = np.concatenate([np.linspace(p, q, max(1, int(np.ceil((q - p) * length / step))) + 1)[:-1] for p, q in zip(pts[:-1], pts[1:])] + [[1.0]])
            sides.append((a + d * pts[:, None], bool(skin)))
        out.append(sides)
    return out


class Break:
    """Where every bundle has given way: a surface over the section. Neighbouring bundles hold together as a shard, whose end is one long slant about
    a height of its own; within it each bundle ends a little higher or lower. What is a tongue on one half is a gap in the other, as in a
    real break, and the two halves fit."""

    def __init__(self, stem, cells, at, rng, shards=22, long=0.055, slant=0.090, tilt=0.06, reach=0.20, rough=0.009, point=None):
        """shards: how many, or for every bundle which one it belongs to. long: how far their heights differ. slant: how much a shard's end falls over
        its width. tilt: how much higher the break is on one side of the timber. reach: how far from `at` a shard may give way. rough: how far
        the bundles of a shard differ. point: True, every shard's middle is the highest; False, the lowest; None, as it comes."""
        self.stem, self.cells, self.at, self.rough, self.seed = stem, cells, at, rough, int(rng.integers(1 << 20))
        loops = [np.concatenate([p[:-1] for p, _ in sides]) for sides in cells]
        centre = np.array([p.mean(0) for p in loops])
        radius = np.linalg.norm(stem.outline, axis=1).mean()
        # Which shard a bundle belongs to: the nearest of some of them, some with a longer arm than others.
        if np.ndim(shards):
            self.shard = np.asarray(shards)
            count = int(self.shard.max()) + 1
        else:
            count = max(1, min(shards, len(cells) - 1))
            heads = centre[rng.choice(len(cells), count, replace=False)]
            spread = np.sqrt(np.pi * radius ** 2 / count)
            self.shard = np.argmin(np.linalg.norm(centre[:, None] - heads[None], axis=2) - rng.uniform(0, 0.55, count) * spread, axis=1)
            _, self.shard = np.unique(self.shard, return_inverse=True)
            count = int(self.shard.max()) + 1
        self.heart = np.array([centre[self.shard == k].mean(0) for k in range(count)])
        size = np.array([np.linalg.norm(np.ptp(np.concatenate([loops[i] for i in np.flatnonzero(self.shard == k)]), axis=0)) for k in range(count)]).clip(0.008)
        a = rng.uniform(0, TAU)
        pull = np.array([np.cos(a), np.sin(a)])                                         # the side that was pulled: its tongues are the longest
        high = at + tilt * self.heart @ pull / radius + 0.6 * long * noise(self.heart / radius, 1.1, self.seed, 2) + rng.laplace(0, long * 0.75, count)
        self.high = np.clip(high, at - reach, at + reach)
        drop = slant * np.exp(rng.normal(0, 0.45, count))
        self.slope, self.second = self._planes(rng, drop, size)
        own = np.exp(rng.normal(np.log(1.8 * rough), 0.5, len(cells)))
        self.centre, self.offset = centre, rng.normal(0, rough, len(cells))
        self.own, self.own2 = self._planes(rng, own, np.array([np.linalg.norm(np.ptp(p, axis=0)) for p in loops]))
        self.point, self.tip = (rng.random(k) < 0.5 if point is None else np.full(k, point) for k in (count, len(cells)))      # the point is the lower half's or the upper's
        low, top = zip(*[(v.min(), v.max()) for v in (self.height(i, p) for i, p in enumerate(loops))])
        self.low, self.top = min(low), max(top)

    @staticmethod
    def _planes(rng, drop, size):
        """Two slants for each, falling by `drop` over its `size`, the second to another side."""
        a = rng.uniform(0, TAU, len(drop))
        b = a + rng.choice([-1, 1], len(drop)) * rng.uniform(1.4, 2.8, len(drop))
        k = (drop / size)[:, None]
        return np.stack([np.cos(a), np.sin(a)], 1) * k, np.stack([np.cos(b), np.sin(b)], 1) * k * rng.uniform(0.4, 1.1, len(drop))[:, None]

    def height(self, i, q):
        k = self.shard[i]
        h = self.high[k] + self.offset[i]
        for d, one, two, point in ((q - self.heart[k], self.slope[k], self.second[k], self.point[k]), (q - self.centre[i], self.own[i], self.own2[i], self.tip[i])):
            h = h + (np.minimum if point else np.maximum)(d @ one, d @ two)
        # Single fibres end a few millimetres above and below the cut.
        return h + 0.5 * self.rough * noise(np.concatenate([q * 420, np.full((len(q), 1), i * 7.3)], 1), 1.0, self.seed, 2)


def torn(out, br, keep, root, rng, loose=0.10, gap=0.06, tone=1.0, rot=0.0, cells=None, hairs=40, reach=0.055, row=0.026, swing=(5, 14)):
    """Adds the torn end of a timber to the mesh `out`: every bundle from the height `root` (a row of the grid, where the sound timber stops) to the
    break. keep: -1 the half before the break, 1 the half behind it. loose: share of the shards that have come away and stand off. gap: how
    much thinner a shard is at its tip. rot: how far from the surface the wood has gone brown, metres. hairs: how many single fibres stand off,
    reach: the longest of them. row: how far apart the rows of triangles are. root None: the bundles `cells` alone, torn at both ends (br: the two breaks, of the same bundles)."""
    first = br[0] if root is None else br
    stem = first.stem
    roots, count = [], len(first.heart)
    # How each shard has moved: which way it leans, how far, from which height on, and its tone.
    away = unit(first.heart + rng.normal(0, 0.012, first.heart.shape))
    away = away[:, :1] * stem.side + away[:, 1:] * stem.up
    free = (rng.random(count) < loose) & (root is not None)
    lean = np.tan(np.radians(np.where(free, rng.uniform(*swing, count), np.abs(rng.normal(0, 0.8, count)))))
    begin = np.where(free, rng.uniform(0.0, 0.35, count), 0.0)
    tint = tone * rng.uniform(0.86, 1.06, (count, 1)) * mix(np.ones(3), np.array([0.90, 0.80, 0.72]), np.clip(rng.normal(0.35, 0.35, count), 0, 1))
    hearts = stem.fan(first.heart)

    def paint(d, h, c):
        """The torn wood's colour: grey where the weather had reached it, brown where it had begun to rot."""
        grey = np.exp(-(np.maximum(d, 0) / 0.0011) ** 1.3)[:, None]
        c = c * (1 - 0.60 * grey * np.array([0.70, 0.62, 0.42]))
        if rot:
            k = (1 - smooth(rot * 0.35, rot * 1.2, d + 0.35 * rot * noise(np.stack([d * 300, h * 60, 0 * h], 1), 1.0, first.seed + 5, 2)))[:, None]
            c = c * mix(np.ones(3), np.array([0.46, 0.35, 0.26]), 0.9 * k)
        return np.clip(c, 0, 1)

    for i in (range(len(first.cells)) if cells is None else cells):
        sides, k = first.cells[i], first.shard[i]
        loop = np.concatenate([p[:-1] for p, _ in sides])
        starts = np.cumsum([0] + [len(p) - 1 for p, _ in sides])
        fan = stem.fan(loop)
        inward = lambda f, q: (1 - (f[1] + f[2])) * np.linalg.norm(q, axis=1) / np.maximum(f[1] + f[2], 0.05)
        depth = inward(fan, loop)
        if root is None:
            lo = br[0].height(i, loop)
            hi = np.maximum(br[1].height(i, loop), lo + 0.004)
        elif keep < 0:
            lo, hi = np.full(len(loop), root), np.maximum(br.height(i, loop), root + 0.002)
        else:
            lo, hi = np.minimum(br.height(i, loop), root - 0.002), np.full(len(loop), root)
        rows = int(np.clip(np.ceil(np.mean(hi - lo) / row), 2, 8)) + 1
        t = np.linspace(0, 1, rows)
        s = lo + (hi - lo) * t[:, None]                             # row, point of the outline
        # The shard's own length, the same for all its bundles, so that they move together.
        far = (abs(first.high[k] - root) + 0.03) if root is not None else 1.0
        colour = tint[k] * rng.uniform(0.94, 1.05)
        shift = rng.random(2)

        def place(ss, f):
            """Points at the heights ss (rows x points), moved as this shard has moved."""
            x = stem.at(ss.ravel(), tuple(np.tile(a, len(ss)) for a in f)).reshape(*ss.shape, 3)
            c = stem.at(ss.ravel(), tuple(np.full(ss.size, a[k]) for a in hearts)).reshape(*ss.shape, 3)
            if root is None:
                u = np.abs(ss - 0.5 * (br[0].high[k] + br[1].high[k])) / max(0.5 * (br[1].high[k] - br[0].high[k]), 0.01)
                return x + (c - x) * (gap * np.clip(u, 0, 1.3) ** 1.5)[..., None]
            u = np.abs(ss - root) / far
            x = x + (c - x) * (gap * np.clip(u, 0, 1.5) ** 0.8)[..., None]
            return x + away[k] * (np.clip((u - begin[k]) / (1 - begin[k]), 0, 1.6) ** 1.5 * lean[k] * far * (1 - begin[k]))[..., None]

        x = place(s, fan)
        for n, (pts, skin) in enumerate(sides):
            col = np.arange(starts[n], starts[n + 1] + 1) % len(loop)
            p, ss = x[:, col], s[:, col]
            f = grid_faces(rows, len(col))
            if skin:
                column = np.unwrap(fan[0][col] + fan[2][col] / np.maximum(fan[1][col] + fan[2][col], 1e-9), period=stem.p.shape[1] - 1)
                normal, uv, c = stem.surface(ss.ravel(), np.tile(column, rows))
                out.add(stem.material, p.reshape(-1, 3), f, unit(normal), uv, c, tag="skin")
                continue
            along = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))])
            uv = np.stack(np.broadcast_arrays(along[None] / 0.20 + shift[0] + 0.37 * n, ss / 0.40 + shift[1]), -1).reshape(-1, 2)
            grain = noise(np.stack([along[None].repeat(rows, 0).ravel() * 90 + n * 9, ss.ravel() * 7, np.full(ss.size, i * 3.1)], 1), 1.0, first.seed + 9, 2)
            out.add(FRESH, p.reshape(-1, 3), f, None, uv, paint(np.tile(depth[col], rows), ss.ravel(), colour * (1 + 0.10 * grain)[:, None]), tag="torn")
        # The slanting cut itself.
        a, b = loop.min(0), loop.max(0)
        g = np.stack(np.meshgrid(np.arange(a[0], b[0], 0.0042), np.arange(a[1], b[1], 0.0042), indexing="ij"), -1).reshape(-1, 2)
        g = np.concatenate([g + rng.normal(0, 0.0009, g.shape), *(np.arange(0.004, np.linalg.norm(b - a) + np.linalg.norm(a), 0.0042)[:, None] * c for c in stem.cracks)])
        e = np.roll(loop, -1, 0) - loop
        inside = e[None, :, 0] * (g[:, None, 1] - loop[None, :, 1]) - e[None, :, 1] * (g[:, None, 0] - loop[None, :, 0])
        g = g[(inside / np.maximum(np.linalg.norm(e, axis=1), 1e-9)).min(1) > 0.0014]
        q = np.concatenate([loop, g])
        tri = Delaunay(q).simplices if len(q) > 3 else np.array([[0, 1, 2]])
        a, b, c = q[tri[:, 0]], q[tri[:, 1]], q[tri[:, 2]]
        area = (b - a)[:, 0] * (c - a)[:, 1] - (b - a)[:, 1] * (c - a)[:, 0]
        fq = stem.fan(q)
        # A flat triangle between three points of the outline would lie across the mouth of a crack.
        flat = np.abs(area) / np.maximum(np.max([np.linalg.norm(b - a, axis=1), np.linalg.norm(c - b, axis=1), np.linalg.norm(a - c, axis=1)], 0), 1e-9)
        flat = (flat < 0.0006) & ((fq[1] + fq[2])[tri] > 1 - 1e-6).all(1)
        tri = np.where((area < 0)[:, None], tri[:, ::-1], tri)[(np.abs(area) > 1e-9) & ~flat]
        for end in ((0, 1) if root is None else ((1,) if keep < 0 else (0,))):
            at = br[end] if root is None else br
            h = at.height(i, q)
            h = np.maximum(h, root + 0.002) if keep < 0 and root is not None else np.minimum(h, root - 0.002) if root is not None else h
            h[:len(loop)] = hi if end else lo
            if root is None and end:
                h = np.maximum(h, br[0].height(i, q) + 0.004)
            top = place(h[None], fq)[0]
            across = unit(np.array([-at.slope[k][1], at.slope[k][0]]))
            uv = np.stack([(q @ across) / 0.20 + shift[0], h / 0.40 + shift[1]], 1)
            c = colour * 1.05 * (1 + 0.10 * noise(np.concatenate([q * 160, h[:, None] * 9], 1), 1.0, first.seed + 11, 2))[:, None]
            out.add(FRESH, top, tri if end else tri[:, ::-1], None, uv, paint(inward(fq, q), h, c), tag="torn")
            for j in rng.integers(len(q), size=rng.poisson(hairs / len(first.cells))):
                roots.append((top[j], (1 if end else -1), away[k], colour))
    if root is not None:                                      # the floor of the gaps between them: the timber behind is hollow
        ring = stem.outline if stem.turn > 0 else stem.outline[::-1]
        q = np.concatenate([[[0.0, 0.0]], ring])
        k = np.arange(len(ring))
        f = np.stack([0 * k, 1 + k, 1 + (k + 1) % len(ring)], 1)
        out.add(FRESH, stem.at(np.full(len(q), root), stem.fan(q)), f if keep < 0 else f[:, ::-1], None, q / 0.20, 0.32 * tone, tag="torn")
    # Single fibres and flat slivers that stand off from the cut.
    for x, sign, off, colour in roots:
        d = unit(stem.along * sign + off * rng.normal(0.06, 0.10) + np.cross(stem.along, off) * rng.normal(0, 0.10))
        length = np.exp(rng.uniform(np.log(0.15 * reach), np.log(reach)))
        bow = unit(np.cross(d, rng.normal(size=3))) * length * rng.uniform(0.02, 0.14)
        f = np.array([-0.10, 0.25, 0.55, 0.8, 1.0])[:, None]
        lib.tube(out, FRESH, x + d * length * f + bow * f ** 2, np.array([1.0, 0.9, 0.7, 0.45, 0.12]) * np.exp(rng.uniform(np.log(0.0003), np.log(0.0010))), 4, np.clip(colour * 1.05, 0, 1), caps=False,
                 squash=rng.uniform(0.35, 1.0), up=unit(rng.normal(size=3)), tag="hair")


def halves(m, at, rng, body=0, **how):
    """Tears a timber in two at the height `at`: m holds what its maker laid (the block `body` is its surface). Returns both halves; nails, wire and
    the sawn ends stay with theirs, bark ends a little before the break. how: Break's and torn's arguments by their names; cells: bundles()'s."""
    block = m.blocks[body]
    stem = Stem(block, at)
    cells = bundles(stem, rng, **how.pop("cells", {}))
    br = Break(stem, cells, at, rng, **{k: how.pop(k) for k in ("shards", "long", "slant", "tilt", "reach", "rough") if k in how})
    out = []
    rows, cols = stem.p.shape[:2]
    for keep in (-1, 1):
        part = Mesh(m.name)
        i = int(np.searchsorted(stem.s, br.low - 0.012) - 1) if keep < 0 else int(np.searchsorted(stem.s, br.top + 0.012))
        i = int(np.clip(i, 1, rows - 2))
        f = block["f"]
        row = f // cols
        sound = dict(block, f=f[(row.max(1) <= i) if keep < 0 else (row.min(1) >= i)])
        used, back = np.unique(sound["f"], return_inverse=True)
        sound.update(f=back.reshape(-1, 3), **{k: sound[k][used] for k in ("p", "n", "uv", "c")})
        part.blocks.append(sound)
        torn(part, br, keep, stem.s[i], rng, **how)
        for k, b in enumerate(m.blocks):
            if k == body:
                continue
            h = stem.height(b["p"])
            if b["m"] == BARK:
                edge = stem.s[i] - 0.02 * keep * noise(b["p"], 60, 7, 2) + 0.01 * keep
                rest = lib.cut(b, (h - edge) * keep)[0]
                if rest is not None:
                    part.blocks.append(rest)
            elif (h.mean() - at) * keep > 0:
                part.blocks.append(b)
        out.append(part)
    return out


# ---- a piece ---------------------------------------------------------------------------------------------------------------

LITTLE = ("hair", "staple", "chain", "soil", "tuft")         # what does not hold a piece up


def middle(m):
    """The middle of a mesh's surface, wood and metal by what a square metre of each weighs."""
    total, at = 0.0, np.zeros(3)
    for b in m.blocks:
        a, e, g = (b["p"][b["f"][:, k]] for k in range(3))
        w = np.linalg.norm(np.cross(e - a, g - a), axis=1) * {WOOD: 10.0, FRESH: 4.0, BARK: 1.5, RUST: 12.0, "W_Rural_Plants": 0.0, "W_Rural_Soil": 0.0}.get(b["m"], 7.0)
        total += w.sum()
        at += (w[:, None] * (a + e + g) / 3).sum(0)
    return at / total


def lying(p, origin, along=None):
    """The axes of a body as it lies on level ground, as rows: x along it, y up, z. It lies on that face of its hull which is nearest to its middle:
    there it does not tip over."""
    q = p - origin
    hull = ConvexHull(q)
    up = -hull.equations[np.argmax(hull.equations[:, 3]), :3]
    if along is None:
        w, v = np.linalg.eigh(q.T @ q)
        along = v[:, 2] * (1 if v[np.argmax(np.abs(v[:, 2])), 2] > 0 else -1)
    x = unit(np.asarray(along, float) - up * (up @ along))
    return np.stack([x, up, np.cross(x, up)])


def stood(axes, at):
    """Where a piece was, for the manifest. axes: its x, y and z in the whole's frame, as rows. Unreal's axes are the glTF's with y and z exchanged."""
    swap = np.array([[1.0, 0, 0], [0, 0, 1], [0, 1, 0]])
    turn = Rotation.from_matrix(swap @ np.asarray(axes, float).T @ swap).as_quat()
    return [round(float(v), 3) for v in swap @ np.asarray(at, float) * 100] + [round(float(v), 6) for v in turn]


def piece(name, m, kg, along=None, ao=dict(cell=0.004, reach=0.09, strength=0.6, floor=0.4)):
    """Turns a part of a whole thing into a loose piece's own frame, bakes its shadows and writes it. along: its long axis, else found."""
    origin = middle(m)
    axes = lying(np.concatenate([b["p"] for b in m.blocks if b["tag"] not in LITTLE and not (b["tag"] == "" and b["m"] == RUST)]), origin, along)
    m = m.moved(matrix(axes, -axes @ origin))
    m.bake_ao(ground=False, **ao)
    save(name, m, dict(stood=stood(axes, origin), kg=kg))


def fixed(name, m, at=(0, 0, 0), kg=0.0, ao=dict(cell=0.006, reach=0.12, strength=0.65, floor=0.35)):
    """Writes a piece that is made in place: y up, its origin on the ground at the point `at` of the whole thing (None: it lies where the blow lays it)."""
    if at is not None:
        m = m.moved(-np.asarray(at, float))
    m.bake_ao(**ao)
    save(name, m, dict(kg=kg) if at is None else dict(stood=stood(np.eye(3), at), kg=kg))


def note(name, entry):
    path = os.path.join(ROOT, "manifest.json")
    book = json.load(open(path, encoding="utf-8"))
    key = f"parts/{name}.glb"
    book[key] = {**{k: v for k, v in book.get(key, {}).items() if k not in ("stood", "kg")}, **entry}
    with open(path + ".part", "w", encoding="utf-8") as f:
        json.dump(dict(sorted(book.items())), f, indent=1)
    os.replace(path + ".part", path)


def save(name, m, more):
    m.name = name
    write_glb(os.path.join(OUT, name + ".glb"), m)
    note(name, more)


def whole(module, make):
    """What a maker lays for a whole thing, without the shadows of its standing state and without its file."""
    kept, saved = [], (module.write_glb, Mesh.bake_ao)
    module.write_glb, Mesh.bake_ao = lambda path, m: kept.append(m), lambda self, **how: self
    try:
        make()
    finally:
        module.write_glb, Mesh.bake_ao = saved
    return kept[0]


def some(m, wanted):
    """The blocks of a mesh for which wanted(block) is true, and the others."""
    out = Mesh(m.name), Mesh(m.name)
    for b in m.blocks:
        out[0 if wanted(b) else 1].blocks.append(b)
    return out


# ---- the buck fence --------------------------------------------------------------------------------------------------------

# A rail for each slot of a bay (rural_fences.SLOTS), three whole and two torn: the tones and shapes are those of the standing panels. The last slot is empty in all of them: the game leaves its rail out.
RAILS = {
    "rail_1": (3101, 0, dict(tone=fences.RAIL, r=(0.058, 0.045), bark=0.05)),
    "rail_2": (3102, 1, dict(tone=fences.RAIL, r=(0.054, 0.043), sag=0.012)),
    "rail_3": (3103, 3, dict(tone=fences.RAIL, r=(0.056, 0.044), bark=0.05, sag=0.010)),
}
TORN = {
    ("rail_half_1", "rail_half_2"): (3111, 2, 1.62, dict(tone=fences.RAIL, r=(0.056, 0.045)), dict()),
    ("rail_half_3", "rail_half_4"): (3112, 4, 1.98, dict(tone=fences.RAIL, r=(0.060, 0.047), bark=0.06, sag=0.04), dict(long=0.07, slant=0.10, tilt=0.08, reach=0.24)),
}
LEGS = {"buck_1": (3121, dict(tones=(fences.BROWN, fences.DARK), bark=(0.35, 0.2))), "buck_2": (3122, dict(tones=(fences.DARK, fences.BROWN), bark=(0.1, 0.45), lean=0.03))}
# seed; length, width and depth in metres; kg
SPLINTERS = {"splinter_1": (3131, 0.47, 0.036, 0.016, 0.24), "splinter_2": (3132, 0.31, 0.027, 0.013, 0.10), "splinter_3": (3133, 0.19, 0.020, 0.010, 0.03), "splinter_4": (3134, 0.115, 0.013, 0.007, 0.01)}


def buck_fence(wanted):
    for name, (seed, slot, spec) in RAILS.items():
        if wanted(name):
            m = Mesh()
            fences.rail(m, np.random.default_rng(seed), slot, **spec)
            piece(name, m, 12.5)
    for names, (seed, slot, at, spec, how) in TORN.items():
        if any(map(wanted, names)):
            rng = np.random.default_rng(seed)
            m = Mesh()
            fences.rail(m, rng, slot, **spec)
            for name, part, share in zip(names, halves(m, at, rng, **how), (at / 3.4, 1 - at / 3.4)):
                piece(name, part, round(12.5 * share, 1))
    for name, (seed, spec) in LEGS.items():
        if wanted(name):
            m = Mesh()
            fences.buck(m, np.random.default_rng(seed), **spec)
            piece(name, m, 15.0)
    for name, (seed, *size, kg) in SPLINTERS.items():
        if wanted(name):
            piece(name, splinter(np.random.default_rng(seed), *size), kg)


def splinter(rng, length, wide, deep):
    """A sliver out of a rail's side: the weathered skin on one face, torn along the grain on the others, both ends running out to points."""
    m = Mesh()
    fences.rail(m, rng, 1, tone=np.array(fences.RAIL) * (0.92, 1.08)[int(rng.integers(2))], r=(0.056, 0.046), nails=False)
    at = rng.uniform(1.2, 2.2)
    stem = Stem(m.blocks[0], at)
    cells = bundles(stem, rng, across=0.24 * deep + 0.0010, along=0.16 * wide + 0.0012, step=0.0026)
    centre = np.array([np.concatenate([p[:-1] for p, _ in sides]).mean(0) for sides in cells])
    a = rng.uniform(0, TAU)
    out = np.array([np.cos(a), np.sin(a)])
    edge = (stem.outline @ out).max() - 0.35 * deep
    off = np.hypot((centre @ out - edge) / deep, centre @ np.array([-out[1], out[0]]) / (0.5 * wide))
    cells = [c for c, d in zip(cells, off) if d < 1]
    how = dict(long=0.05 * length, slant=0.62 * length, tilt=0.0, reach=0.14 * length, rough=0.020 * length)
    low = Break(stem, cells, at - 0.36 * length, rng, shards=2, point=False, **how)
    high = Break(stem, cells, at + 0.36 * length, rng, shards=low.shard, point=True, **how)
    m = Mesh()
    torn(m, (low, high), 0, None, rng, gap=0.35, hairs=9, reach=0.12 * length)
    return m


# ---- the wire fence --------------------------------------------------------------------------------------------------------

POSTS = {1: (3201, 0.10, dict(height=1.42, r=(0.076, 0.060), tone=fences.SILVER, lean=2.0, checks=4)), 2: (3202, 0.07, dict(height=1.38, r=(0.070, 0.054), tone=fences.TAN, lean=-3.0, bark=0.25, checks=3))}
COARSE = dict(across=0.0115, along=0.021, step=0.0052)
LOOSE = {"wire_loose_1": (3211, ((3.9, (0.35,)), (3.3, ()), (3.0, (0.7,)))), "wire_loose_2": (3212, ((3.2, ()), (4.2, (0.25, 0.72)), (2.9, (0.5,))))}


def wire_fence(wanted):
    for n, (seed, at, spec) in POSTS.items():
        if wanted(f"wire_post_{n}") or wanted(f"wire_stub_{n}"):
            rng = np.random.default_rng(seed)
            m = Mesh()
            fences.wood_post(m, rng, **spec)
            # An old post breaks at the ground, where it is brown and brittle: short, with a few long splinters where it was still sound.
            stub, post = halves(m, 0.18 + at, rng, shards=22, long=0.030, slant=0.06, tilt=0.045, reach=0.15, rough=0.013, rot=0.006, loose=0.06, cells=COARSE)
            fences.foot_grass(stub, rng, 0, 0.07, 70, 0.15, 0.26)
            piece(f"wire_post_{n}", post, 7.0)
            fixed(f"wire_stub_{n}", stub)
    for name, (seed, strands) in LOOSE.items():
        if wanted(name):
            fixed(name, slack(np.random.default_rng(seed), strands), (1.5, 0, 0), kg=2.0, ao=dict(cell=0.006, reach=0.05, strength=0.4, floor=0.5))
    if wanted("wire_tpost_1"):
        rng = np.random.default_rng(3221)
        m = Mesh()
        fences.t_post(m, rng, 1.38, lean=1.5, rusty=0.35)
        fences.foot_grass(m, rng, 0, 0.02, 40, 0.10)
        for b in m.blocks:
            if b["m"] != "W_Rural_Plants":
                q, n = b["p"] @ QUARTER, b["n"] @ QUARTER                 # its flange towards the car that pushes it over
                b["p"], b["n"] = fold(q, n, 0.02, 0.16, 93, squeeze=0.25)
        fixed("wire_tpost_1", m, None, kg=4.0)


def slack(rng, strands):
    """Strands without their tension: each lies along the fence's line in long bends, with a loop where it sprang back (at which shares of its length),
    touching the ground in places and arching over it between them; where two cross, one lies over the other."""
    m, laid = Mesh(), np.zeros((0, 3))
    for k, (length, loops) in enumerate(strands):
        for _ in range(400):
            s = np.linspace(0, length, int(length / 0.03) + 1)
            turn = 1.0 * noise(np.stack([s, 0 * s + rng.uniform(0, 99)], 1), 1.25, 3, 3)
            for at in loops:
                wide = rng.uniform(0.75, 1.3)
                turn = turn + rng.choice([-1, 1]) * TAU * smooth(0, 1, (s - at * length) / wide + 0.5)
            p = np.cumsum(np.stack([np.cos(turn), 0 * s, np.sin(turn)], 1), 0) * (s[1] - s[0])
            chord = p[-1] - p[0]
            p = p @ rotation((0, 1, 0), np.degrees(np.arctan2(chord[2], chord[0]))).T
            p += np.array([1.5, 0, rng.uniform(-0.25, 0.25)]) + np.array([rng.uniform(-0.15, 0.15), 0, 0]) - (p.min(0) + p.max(0)) / 2
            high = np.clip(noise(np.stack([s, 0 * s + rng.uniform(0, 99)], 1), 2.3, 9, 2) + 0.15, 0, None) ** 1.3 * rng.uniform(0.10, 0.22)
            for at in loops:
                high = high + rng.uniform(0.03, 0.12) * np.exp(-((s - at * length) / 0.3) ** 2)
            p[:, 1] = 0.010 + high
            others = np.concatenate([laid, p])
            d = np.linalg.norm(p[:, None] - others[None], axis=2)
            own = len(laid) + np.arange(len(p))
            d[np.abs(np.arange(len(others))[None] - own[:, None]) < 8] = 1
            if d.min() > 0.011 and np.abs(p[:, 2]).max() < 0.60 and 0.0 < p[:, 0].min() and p[:, 0].max() < 3.0:
                break
        laid = np.concatenate([laid, p])
        fences.strand(m, rng, p, tone=np.array((0.62, 0.55, 0.52)) * rng.uniform(0.85, 1.1), step=0.0185, slot="W_Rural_Rust")      # torn wire has no line that goes on where a strand ends
    return m


# ---- bent steel ------------------------------------------------------------------------------------------------------------

QUARTER = rotation((0, 1, 0), -90).T      # turns what faces +z towards -x


def fold(p, n, low, high, angle, squeeze=0.4):
    """Bends what stands along y over towards +x: straight up to the height `low`, an arc up to `high`, straight again. squeeze: how much the section
    has buckled flat in the arc."""
    length, turn = high - low, np.radians(angle)
    t = np.clip((p[:, 1] - low) / length, 0, 1)
    a = turn * t
    x = p[:, 0] * (1 - squeeze * np.sin(np.pi * t))
    radius = length / turn
    beyond = np.where(p[:, 1] > high, p[:, 1] - high, 0) + np.where(p[:, 1] < low, p[:, 1] - low, 0)
    q = np.stack([radius * (1 - np.cos(a)) + beyond * np.sin(a) + x * np.cos(a), low + radius * np.sin(a) + beyond * np.cos(a) - x * np.sin(a), p[:, 2]], 1)
    return q, np.stack([n[:, 0] * np.cos(a) + n[:, 1] * np.sin(a), n[:, 1] * np.cos(a) - n[:, 0] * np.sin(a), n[:, 2]], 1)


# ---- gates -----------------------------------------------------------------------------------------------------------------

def gates(wanted):
    for kind in ("steel", "wood"):
        if not (wanted("gate_loose_" + kind) or wanted("gate_posts_" + kind)):
            continue
        make = small.THINGS["gate_" + kind]
        m = whole(small, lambda: make("gate_" + kind))
        hook = lambda b: b["tag"] == "iron" and b["p"][:, 0].min() < 0.09
        posts, leaf = some(m, lambda b: b["tag"] in ("post", "postend", "bark", "soil") or hook(b))
        leaf = some(leaf, lambda b: b["tag"] != "chain")[0]
        rng = np.random.default_rng(3300 + len(kind))
        # What is left of the chain hangs from the post it went round.
        small.chain(posts, [(2.80, 0.66, 0.150), (2.82, 0.84, 0.140), (2.86, 0.97, 0.125), (2.95, 1.00, 0.122), (3.042, 1.00, 0.04), (3.042, 1.00, -0.05), (2.95, 1.00, -0.122), (2.86, 0.96, -0.125), (2.83, 0.80, -0.135)])
        if wanted("gate_posts_" + kind):
            fixed("gate_posts_" + kind, posts, ao=dict(cell=0.012, reach=0.25, strength=0.7, floor=0.3))
        if wanted("gate_loose_" + kind):
            (steel_leaf if kind == "steel" else wooden_leaf)(leaf, rng)
            piece("gate_loose_" + kind, leaf, dict(steel=32.0, wood=42.0)[kind], along=(1, 0, 0), ao=dict(cell=0.008, reach=0.2, strength=0.75, floor=0.28))


def steel_leaf(m, rng):
    """The tubes bent where the car's front met them: a crease from top to bottom, deepest at the height of the bumper, and one bar off its weld."""
    for b in m.blocks:
        p = b["p"]
        x, y = p[:, 0], p[:, 1]
        crease = np.exp(-((np.abs(x - 1.55) + 0.02) / 0.55) ** 1.35)
        push = 0.24 * crease * (1 - 0.45 * smooth(0.55, 1.25, y)) + 0.05 * smooth(0.2, 1.2, y) * smooth(1.2, 2.8, x)
        b["p"] = p - np.stack([0.10 * (x - 1.5) * (1 - crease) * 0.3, 0 * x, push], 1)
        b["n"] = unit(b["n"])
    for b in m.blocks:
        b["n"] = bent_normals(b)


def bent_normals(b):
    """Normals after a bend: the surface's own, smooth where the old ones were."""
    fresh = lib.normals_of(b["p"], b["f"])
    return np.where((np.einsum("ij,ij->i", fresh, b["n"]) > 0.5)[:, None], unit(fresh * 0.5 + b["n"] * 0.5), b["n"])


def wooden_leaf(m, rng):
    """Two of the five boards torn through between the uprights: what hangs on one upright only has swung about its nails."""
    at = 0
    for k in range(5):
        board = m.blocks[at:at + 3]
        y = board[0]["p"][:, 1].mean()
        broken = {1: 0.80, 2: 1.86}.get(k)
        if broken is None:
            at += 3
            continue
        one = Mesh()
        one.blocks = board
        first = board[0]["p"][:, 0].min()
        left, right = halves(one, broken - first, rng, shards=9, long=0.055, slant=0.085, tilt=0.07, reach=0.22, loose=0.12, gap=0.03, hairs=30, row=0.05, cells=dict(across=0.0085, along=0.024, pith=(0.0, 0.16), step=0.012))
        side, pivot, turn = (left, 0.27, -7.0) if k == 1 else (right, 2.71, -5.5)
        c = np.array([pivot, y, 0])
        side.blocks = side.moved(matrix(rotation((0, 0, 1), turn), c - rotation((0, 0, 1), turn) @ c)).blocks
        m.blocks[at:at + 3] = left.blocks + right.blocks
        at += len(left.blocks) + len(right.blocks)


# ---- letter boxes ----------------------------------------------------------------------------------------------------------

# Where each post is torn above the ground, and what the upper part weighs. The third stands on a pipe in a milk can and goes as a whole.
BOXES = {1: (3401, 0.27, 6.0), 2: (3402, 0.31, 21.0), 3: (3403, None, 9.0), 4: (3404, 0.34, 12.0)}


def boxes(wanted):
    for kind, (seed, at, kg) in BOXES.items():
        loose, left = f"box_loose_{kind}", {1: "box_stub"}.get(kind, f"box_stub_{kind}")
        if not (wanted(loose) or (at and wanted(left))):
            continue
        rng = np.random.default_rng(seed)
        m = whole(small, lambda: small.THINGS[f"mailbox_{kind}"](f"mailbox_{kind}"))
        stubs, m = some(m, lambda b: b["tag"] == "soil")
        if at:
            # The posts one by one: each is its surface with the ends and the bark that belong to it.
            posts, m = some(m, lambda b: b["tag"] in ("post", "postend", "bark"))
            starts = [i for i, b in enumerate(posts.blocks) if b["tag"] == "post" and (i == 0 or posts.blocks[i - 1]["tag"] != "post")]
            for i, j in zip(starts, starts[1:] + [len(posts.blocks)]):
                one = Mesh()
                one.blocks = posts.blocks[i:j]
                foot = 0.50 if kind == 4 else 0.45
                low, high = halves(one, foot + at + rng.normal(0, 0.015), rng, shards=11, long=0.040, slant=0.060, tilt=0.05, reach=0.16, rot=0.005, hairs=30, row=0.036, cells=dict(across=0.0135, along=0.024, step=0.0080))
                stubs.merge(low)
                m.merge(high)
            if wanted(left):
                fixed(left, stubs, (0, 0, -0.20) if kind == 1 else (0, 0, 0))
        else:
            lib.lathe(m, RUST, [(0.0005, -0.052), (0.166, -0.052), (0.17, -0.060)], 28, c=(0.62, 0.56, 0.50), tag="can")      # the can's bottom, which its maker left out: it stood on the ground
        if wanted(loose):
            piece(loose, m, kg, along=(1, 0, 0) if kind == 2 else (0, 1, 0), ao=dict(cell=0.006, reach=0.2, strength=0.7, floor=0.3))


# ---- the steel package's things --------------------------------------------------------------------------------------------

def steel(name, asset, kg, change=None, along=None):
    """Weathers a part of a steel thing as it stood and writes it as a piece. change(points, normals): bends it first; it is then made in place."""
    kept, saved = [], kit.write_glb
    kit.write_glb = lambda path, title, p, colours, materials: kept.append((p, colours, materials))
    try:
        asset.finish(ao=(0.12, 1.5), samples=32, ground=signs.GROUND if change else None, report=False)
    finally:
        kit.write_glb = saved
    p, colours, materials = kept[0]
    entry = dict(kg=kg)
    if change:
        p.v, p.n = change(p.v, p.n)
    else:
        a, e, g = (p.v[p.f[:, k]] for k in range(3))
        w = np.linalg.norm(np.cross(e - a, g - a), axis=1)[:, None]
        origin = (w * (a + e + g) / 3).sum(0) / w.sum()
        axes = lying(p.v, origin, along)
        p.v, p.n = (p.v - origin) @ axes.T, p.n @ axes.T
        entry["stood"] = stood(axes, origin)
    path = os.path.join(OUT, name + ".glb")
    kit.write_glb(path, name, p, colours, materials)
    away(path)
    names = list(kit.MATERIALS)
    count = {names[k]: int(n) for k, n in zip(*np.unique(materials[p.f[:, 0]], return_counts=True))}
    note(name, dict(file=f"parts/{name}.glb", triangles=len(p.f), vertices=len(p.v), materials=count, min=[round(float(v), 3) for v in p.v.min(0)], max=[round(float(v), 3) for v in p.v.max(0)], bytes=os.path.getsize(path), nodes=[name], **entry))
    print(f"  parts/{name}.glb: {len(p.f)} triangles, {len(count)} materials, y {p.v[:, 1].min():.2f}..{p.v[:, 1].max():.2f}", flush=True)


def away(path):
    """The file lies in the rural package, its textures in the steel one: writes their addresses anew."""
    with open(path, "rb") as f:
        data = f.read()
    n = int.from_bytes(data[12:16], "little")
    text = data[20:20 + n].decode().rstrip().replace('"textures/', '"../../Steel/textures/').encode()
    text += b" " * (-len(text) % 4)
    body = data[20 + n:]
    with open(path, "wb") as f:
        f.write(b"glTF" + (2).to_bytes(4, "little") + (20 + len(text) + len(body)).to_bytes(4, "little") + len(text).to_bytes(4, "little") + b"JSON" + text + body)


def only(asset, wanted):
    """Keeps of an asset's parts the triangles whose middle wanted(material, points) allows."""
    kept = []
    for part, material, *rest in asset.parts:
        keep = wanted(material, part.v[part.f].mean(1))
        if keep.any():
            used, back = np.unique(part.f[keep], return_inverse=True)
            kept.append((kit.Part(part.v[used], part.n[used], part.uv[used], back.reshape(-1, 3), part.e[used]), material, *(r[used] if isinstance(r, np.ndarray) else r for r in rest)))
    asset.parts = kept
    return asset


def sawhorses(wanted):
    for n, (letter, seed) in enumerate((("a", 160), ("b", 161)), 1):
        if wanted(f"sawhorse_board_{n}"):
            asset = signs.barricade("part", "stripe_" + letter, seed, 0)
            asset.parts = asset.parts[:6]
            asset.sources = []
            steel(f"sawhorse_board_{n}", asset, 7.0, along=(1, 0, 0))
    if wanted("sawhorse_leg"):
        asset = signs.barricade("part", "stripe_a", 160, 0)
        asset.parts = asset.parts[10:13] + only(kit_like(asset, asset.parts[13:14]), lambda m, p: p[:, 0] > 0).parts
        asset.sources = [s[s[:, 0] > 0] for s in asset.sources]
        steel("sawhorse_leg", asset, 6.0, along=(0, 1, 0))
    if wanted("sawhorse_rail"):
        asset = signs.barricade("part", "stripe_a", 160, 0)
        asset.parts, asset.sources = asset.parts[6:7], []
        steel("sawhorse_rail", asset, 2.0, along=(1, 0, 0))
    if wanted("sawhorse_bag"):
        asset = kit.Asset("part", 160)
        asset.add(slumped(signs.sandbag(160)), "W_Steel_Concrete", (0.90, 0.80, 0.62), 0.0, dirt=1.3)
        steel("sawhorse_bag", asset, 18.0)


def slumped(bag, rows=85, around=57):
    """A sandbag that has come off its brace: laid out straight, its underside on the ground all along. rows, around: the grid of its cloth."""
    p = bag.v[:rows * around].reshape(rows, around, 3)
    c = p[:, :-1].mean(1)
    t = unit(np.gradient(c[:, :2], axis=0))
    n = np.stack([-t[:, 1], t[:, 0]], 1)
    s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(c, axis=0), axis=1))])
    row = np.repeat(np.arange(rows), around)
    row = np.concatenate([row, np.full(len(bag.v) - len(row), np.argmin(np.linalg.norm(c - bag.v[rows * around:].mean(0), axis=1)))])      # the string round its neck

    def turned(v, at):
        return np.stack([(v[:, :2] * t[row]).sum(1) + at[:, 0], (v[:, :2] * n[row]).sum(1) + at[:, 1], v[:, 2]], 1)
    low = ndimage.gaussian_filter1d(((p - c[:, None])[..., :2] * n[:, None]).sum(2).min(1), 3.0)
    v = turned(bag.v - np.concatenate([c[row][:, :2], np.zeros((len(row), 1))], 1), np.stack([s - s[-1] / 2, -low], 1)[row])
    v[:, 1] = np.maximum(v[:, 1], 0.004 + 0.1 * (v[:, 1] - 0.004))
    return kit.Part(v, turned(bag.n, np.zeros((len(row), 2))), bag.uv, bag.f, bag.e)


def kit_like(asset, parts):
    other = kit.Asset(asset.name, asset.seed)
    other.parts = parts
    return other


# colour, seed and kind of the standing one; how high its far end lies, and by how many degrees the post has twisted
MARKERS = {"marker_flat_amber_1": ("a", 140, 0, 0.004, 0.0), "marker_flat_amber_2": ("a", 141, 1, 0.075, 6.0), "marker_flat_white_1": ("w", 142, 2, 0.045, -4.0), "marker_flat_white_2": ("w", 143, 3, 0.004, 3.0)}


def markers(wanted):
    """The delineator struck at its bumper's height from in front: bent over ten centimetres above the ground, its reflector to the sky."""
    for name, (colour, seed, kind, end, turn) in MARKERS.items():
        if not wanted(name):
            continue
        asset = signs.delineator("part", colour, seed, kind)
        for i, (part, *rest) in enumerate(asset.parts):
            if len(part.f) > 1000:                             # the post: rows close enough to bend
                asset.parts[i] = finer(asset.parts[i], 0.0, 0.20, 0.014)

        def bend(p, n):
            p, n = p @ QUARTER, n @ QUARTER
            twist = rotation((1, 0, 0), turn)

            def flat(angle):
                q, m = fold(p, n, 0.05, 0.15, angle)
                far = smooth(0.10, 0.9, q[:, 0])[:, None]
                c = np.array([0, 0.10, 0])
                return (q - c) * (1 - far) + (q - c) @ twist.T * far + c, unit(m * (1 - far) + m @ twist.T * far)
            low, high = 60.0, 120.0
            for _ in range(24):                                # it stood askew: the angle that brings its end down to where it is to lie
                angle = 0.5 * (low + high)
                q = flat(angle)[0]
                low, high = (angle, high) if q[q[:, 0] > 0.6, 1].min() > end else (low, angle)
            return flat(angle)
        steel(name, asset, 3.0, change=bend)


def finer(entry, low, high, size):
    """Splits the triangles of an asset's part between two heights: their neighbours outside stay as they are, since a bend keeps every level straight."""
    part, material, *rest = entry
    y = part.v[part.f][..., 1]
    inside = (y.min(1) < high) & (y.max(1) > low)
    band = kit.subdivide(kit.Part(part.v, part.n, part.uv, part.f[inside], part.e), size)
    joined = kit.join([kit.Part(part.v, part.n, part.uv, part.f[~inside], part.e), band])
    grown = []
    for r in rest:
        if isinstance(r, np.ndarray) and len(r) == len(part.v):
            r = np.concatenate([r, r, np.broadcast_to(r[:1], (len(joined.v) - 2 * len(r), *r.shape[1:]))])
        grown.append(r)
    return (joined, material, *grown)


if __name__ == "__main__":
    asked = sys.argv[1:]
    want = lambda name: not asked or any(name.startswith(a) for a in asked)
    print("parts")
    if want("textures"):
        textures.save("fresh", *fresh())
    for make in (buck_fence, wire_fence, gates, boxes, sawhorses, markers):
        make(want)
