"""The gravel strips beside the asphalt as meshes of their own: Import/World/Road/shoulders.glb, one node Shoulder-<path> each, in the track's axes.

Usage: python road_edge.py <Import/track.glb> <Import/World/Terrain/heights.npz> <Import/World/Road/shoulders.glb>

The export's strips begin exactly where the asphalt ends, two edges laid side by side: a dark hairline ran along every road, the gap between them. Here the
gravel reaches a hand's breadth under the asphalt, a finger lower, so that the road has a rim and nothing shows between the two. Everything else (heights,
texture coordinates, normals, tangents, the baked shade) is the export's, so the wheels stand on what is drawn. Between two branches that part or meet the strips are
road_fork.py's: they fill the gap and end at its middle. At a bridge's head the gravel runs on to the deck's end and down to the ground beside it (banks()).

Where the road is banked the strip stands before the driver as a slope of earth, and flat it looked like a wall of clay: there it is made again on a fine grid, with the rills the rain has
cut, clods, and a foot that runs out over the ground (rilled()). The simulation knows the flat strip only, so the ridges rise a few centimetres over it and no more. Where the strip's
outer edge hangs over the ground, an apron of gravel closes the gap (aprons()).
Beside the strips: shaped.npz, the points and normals of all that is not flat, on which road_place.py and scatter.py set their stones and tufts.
"""
import json
import os
import struct
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from glb import Writer

STRIP = 2.6                                                                    # metres from the asphalt's edge to the strip's end
COLUMNS = np.array([-0.16, 0.0, 0.5, 1.1, 1.8, STRIP])                          # metres out from the asphalt's edge; the first lies under it
UNDER = 0.014
DECKS = {"Final": (111.0, 161.0), "Stunt": (1719.5, 1809.0)}                    # metres along each road: steel_overpass.py's SITES
TYPES = {5121: np.uint8, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
WIDTH = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}


def reader(path):
    data = open(path, "rb").read()
    size = struct.unpack("<I", data[12:16])[0]
    doc, blob = json.loads(data[20:20 + size]), data[28 + size:]

    def accessor(number):
        a = doc["accessors"][number]
        view = doc["bufferViews"][a["bufferView"]]
        kind, width = np.dtype(TYPES[a["componentType"]]), WIDTH[a["type"]]
        stride = view.get("byteStride") or kind.itemsize * width
        raw = np.frombuffer(blob, np.uint8, stride * (a["count"] - 1) + kind.itemsize * width, view.get("byteOffset", 0) + a.get("byteOffset", 0))
        rows = np.lib.stride_tricks.as_strided(raw, (a["count"], kind.itemsize * width), (stride, 1)).copy().view(kind).reshape(a["count"], width)
        return rows / np.iinfo(kind).max if a.get("normalized") else rows
    return doc, accessor


class Ground:
    """The drawn terrain beside the road: its triangles (terrain.py: one-metre cells, their diagonals by turns), and a smooth surface through the same corners."""

    def __init__(self, terrain):
        from scipy import ndimage as ndi
        self.drawn = np.load(terrain)["drawn"].astype(np.float64)
        self.half = (self.drawn.shape[0] - 1) // 2
        self.spline, self.ndi = ndi.spline_filter(self.drawn, 3), ndi

    def facets(self, q):
        i, j = (np.floor(q[..., k]).astype(int) for k in (0, 1))
        x, z = q[..., 0] - i, q[..., 1] - j
        a, b, c, d = (self.drawn[j + self.half + v, i + self.half + u] for u, v in ((0, 0), (1, 0), (0, 1), (1, 1)))
        even = np.where(x >= z, a + (b - a) * x + (d - b) * z, a + (c - a) * z + (d - c) * x)
        odd = np.where(x + z <= 1.0, a + (b - a) * x + (c - a) * z, d + (c - d) * (1.0 - x) + (b - d) * (1.0 - z))
        return np.where((i + j) % 2 == 0, even, odd)

    def smooth(self, q):
        return self.ndi.map_coordinates(self.spline, [q[..., 1] + self.half, q[..., 0] + self.half], order=3, prefilter=False, mode="nearest")


def even(low, high, x):
    t = np.clip((x - low) / (high - low), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def waves(seed, x, y):
    """Smooth noise from -1 to 1 whose hills are about a unit wide."""
    table = np.random.default_rng(seed).uniform(-1.0, 1.0, (512, 512))
    i, j = np.floor(x).astype(int), np.floor(y).astype(int)
    u, v = (t * t * t * (t * (t * 6.0 - 15.0) + 10.0) for t in (x - i, y - j))
    at = lambda a, b: table[(i + a) % 512, (j + b) % 512]
    return (at(0, 0) * (1 - u) + at(1, 0) * u) * (1 - v) + (at(0, 1) * (1 - u) + at(1, 1) * u) * v


def runs(made, skip=()):
    """The strip's quads in rows: for each stretch of one side without a gap the numbers of its quads, one after the other along the road; those in skip are left out."""
    p = made["position"]
    ahead, out = p[:, 1, 1] - p[:, 0, 1], p[:, 0, -1] - p[:, 0, 1]
    left = np.cross(ahead, out)[:, 1] > 0.0
    for side in (True, False):
        q = np.setdiff1d(np.flatnonzero(left == side), skip)
        q = q[np.argsort(made["uv0"][q, 0, 1, 1], kind="stable")]
        if len(q):
            yield from np.split(q, np.flatnonzero(np.linalg.norm(p[q[1:], 0, 1] - p[q[:-1], 1, 1], axis=1) > 0.02) + 1)


def rows_of(made, q):
    """The rows of points across the strip at the ends of the quads q, and the metres along the road there."""
    p, v = made["position"][q], made["uv0"][q]
    return np.concatenate([p[:, 0], p[-1:, 1]]), np.concatenate([v[:, 0, 1, 1], v[-1:, 1, 1, 1]])


def finish(p, u, v, flat=None, keep=None):
    """A part of a strip's mesh from a grid of points: normals from the points, or as much of flat as keep says; u, v: texture coordinates of the same shape."""
    from road_fork import grid, tangents, unit
    normal = np.cross(np.gradient(p, axis=0), np.gradient(p, axis=1))
    normal = np.where(np.linalg.norm(normal, axis=-1, keepdims=True) < 1e-10, (0.0, 1.0, 0.0), normal)      # columns that lie on one another where the slope begins
    normal = unit(normal * np.where(normal[..., 1:2] < 0.0, -1.0, 1.0))
    if flat is not None:
        normal = unit(flat * keep[..., None] + normal * (1.0 - keep[..., None]))
    points, normal = p.reshape(-1, 3), normal.reshape(-1, 3)
    ahead = np.gradient(p, axis=0) * np.sign(v[-1, 0] - v[0, 0])
    return dict(position=points, index=grid(*p.shape[:2], points), material="W_Road_Shoulder", normal=normal, tangent=tangents(normal, ahead.reshape(-1, 3)),
                colour=np.ones((len(points), 4)), uv0=np.stack([u, v], -1).reshape(-1, 2))


STEEP = (0.14, 0.40)                                                            # the strip's own slope across from which the rain cuts it, and at which the rills are at their deepest
# Metres along the road between two rows of the rilled strip. Nanite keeps a texture coordinate as a float of 14 bits: between 1024 and 2048 m to a sixteenth of a metre. Rows that lie on the sixteenths
# are kept exactly; at 0.055 two rows had one coordinate and the next was a leap, and the bank was a stack of slices (0.96). Beyond 2048 m it would have to be an eighth.
FINE = 0.0625
OUT = np.array([-0.16, 0.0, 0.10, 0.22, 0.36, 0.52, 0.70, 0.90, 1.10, 1.32, 1.55, 1.80, 2.05, 2.32, STRIP, 2.86, 3.12, 3.38, 3.64, 3.90, 4.20])


def rilled(made, q, ground, seed):
    """The quads q of a banked stretch again on a fine grid."""
    from road_fork import unit
    rows, along = rows_of(made, q)
    fall = rows[:, -1] - rows[:, 1]
    level = np.linalg.norm(fall[:, [0, 2]], axis=1)
    steep = even(*STEEP, np.abs(fall[:, 1]) / level)
    s = np.arange(np.ceil(along[0] / FINE + 0.3), np.floor(along[-1] / FINE - 0.3) + 1.0) * FINE
    s = np.concatenate([along[:1], s, along[-1:]])
    k = np.clip(np.searchsorted(along, s, side="right") - 1, 0, len(along) - 2)
    t = (s - along[k]) / (along[k + 1] - along[k])
    between = lambda a: a[k] * (1.0 - t).reshape(-1, *[1] * (a.ndim - 1)) + a[k + 1] * t.reshape(-1, *[1] * (a.ndim - 1))
    inner, outer, rim, w = between(rows[:, 1]), between(rows[:, -1]), between(rows[:, 0]), between(steep)[:, None]
    # From the strip's outer edge the slope runs on over the terrain, here further, there less far, and dips under it.
    reach = STRIP + w * (1.15 + 0.45 * waves(seed, s / 2.6, s * 0.0)[:, None] + 0.20 * waves(seed + 1, s / 0.7, s * 0.0)[:, None])
    d = np.where(OUT <= STRIP, OUT, STRIP + (OUT - STRIP) / (OUT[-1] - STRIP) * (reach - STRIP))
    p = inner[:, None] + (outer - inner)[:, None] * (d / STRIP)[..., None]
    p[:, 0] = rim
    x, y = s[:, None] + 0.0 * d, d
    beyond = d > STRIP + 1e-9
    smooth_ground, facets = ground.smooth(p[..., [0, 2]]), ground.facets(p[..., [0, 2]])
    edge = p[:, OUT == STRIP, 1] - smooth_ground[:, OUT == STRIP]
    p[..., 1] = np.where(beyond, smooth_ground + edge * np.exp(-(d - STRIP) / 0.5), p[..., 1])
    # The water runs away from the asphalt where the strip falls from it, and towards it on the bend's outer side; a rill deepens on its way and drops its load at its foot.
    up = (fall[:, 1] > 0.0).mean() > 0.5
    way = even(3.7, 1.2, y) if up else even(0.25, 1.9, y)
    foot = even(0.22, 0.75, y) if up else even(4.0, 3.0, y)
    wander = 0.42 * waves(seed + 2, x / 1.3, y / 0.9) + 0.09 * waves(seed + 3, x / 0.45, y / 0.40)
    cut = np.zeros_like(x)
    # Few of them, winding, at uneven distances, and none at all on half of the slope: two sets every 47 and 23 cm, straight from top to bottom, were combed fur (0.96).
    for number, (spacing, depth) in enumerate(((1.45, 1.0), (0.62, 0.55))):
        # Each line where this noise crosses zero is a rill; the noise over its own slope is the way to that line in metres.
        line = waves(seed + 10 + number, (x + wander) / spacing, y / 1.7)
        aside = np.abs(line) / np.maximum(np.abs(np.gradient(line, s, axis=0)), 0.45 / spacing)
        half = (0.080 + 0.105 * way) * (1.0 if number == 0 else 0.7)
        cut = np.maximum(cut, depth * (1.0 - even(0.012, half, aside)) * np.clip(0.20 + 1.15 * waves(seed + 20 + number, x / 2.6, y / 2.4), 0.0, 1.0))
    cut *= (0.35 + 0.65 * way) * foot * even(0.08, 0.50, y)
    fan = even(0.10, 0.45, y) * even(1.10, 0.55, y) if up else even(2.5, 3.1, y) * even(4.1, 3.5, y)
    # Loose earth is lumps on lumps, as broad as they are long: single clods where a patch of the slope has slipped, and swells of an arm's length.
    clods = 0.046 * np.maximum(waves(seed + 6, x / 0.24, y / 0.24) + 0.5 * waves(seed + 5, x / 0.13, y / 0.13), -0.25) * even(-0.5, 0.5, waves(seed + 9, x / 1.4, y / 1.2)) + 0.045 * waves(seed + 7, x / 0.75, y / 0.75) + 0.050 * waves(seed + 4, x / 2.1, y / 1.7)
    raised = 0.085 * even(0.20, 1.6, y) + 0.035 * fan * even(-0.2, 0.7, waves(seed + 8, x / 0.7, y / 3.0)) + clods * even(0.12, 0.6, y) - 0.095 * cut          # deeper and narrower, their walls stood at 70 degrees, as no loose gravel does
    p[..., 1] += w * raised
    # Above the terrain as far as the slope reaches, and at its end under it. On the flat the terrain's lip covers the strip's outer edge; it comes out from under it as the bend steepens.
    p[..., 1] += np.where(y > 0.05, np.maximum(facets + 0.010 - p[..., 1], 0.0) * even(0.1, 0.5, w), 0.0)
    end = even(reach - 0.55, reach, y) * beyond
    p[..., 1] = p[..., 1] * (1.0 - end) + end * (facets - 0.07)
    flat = unit(np.cross(np.gradient(p[:, 1], axis=0), outer - inner))
    flat *= np.where(flat[:, 1:2] < 0.0, -1.0, 1.0)
    keep = 1.0 - w * even(0.02, 0.30, y)
    return finish(p, d / STRIP, x, flat[:, None], keep)


def aprons(made, ground, taken):
    """Slopes of gravel under the strip's outer edge where it hangs over the ground: seen from the road's other side the strip ended there as a slab with a black gap under it.
    taken: quads that rilled() has made."""
    for q in runs(made, taken):
        rows, along = rows_of(made, q)
        edge, out = rows[:, -1], (rows[:, -1] - rows[:, 1]) * (1, 0, 1)
        out /= np.linalg.norm(out, axis=1, keepdims=True)
        hangs = (edge[:, 1] - ground.facets(edge[:, [0, 2]])) > 0.012
        for part in np.split(np.flatnonzero(hangs), np.flatnonzero(np.diff(np.flatnonzero(hangs)) > 2) + 1):
            if not len(part):
                continue
            part = np.arange(max(part[0] - 1, 0), min(part[-1] + 2, len(edge)))
            if len(part) < 2:
                continue
            away = np.array([0.0, 0.06, 0.15, 0.30, 0.50, 0.80, 1.15, 1.6])
            p = edge[part][:, None] + out[part][:, None] * away[None, :, None]
            uneven = 0.035 * waves(77, p[..., 0] / 0.5, p[..., 2] / 0.5) * np.minimum(away / 0.3, 1.0)
            p[..., 1] = np.maximum(edge[part][:, None, 1] - 0.55 * away ** 2 / (away + 0.10) + uneven, ground.facets(p[..., [0, 2]]) - 0.06)
            print(f"  an apron from {along[part[0]]:.1f} to {along[part[-1]]:.1f} m, {(edge[part][:, 1] - ground.facets(edge[part][:, [0, 2]])).max():.2f} m high")
            yield finish(p, 1.0 + np.broadcast_to(away, p.shape[:2]) / STRIP, np.broadcast_to(along[part][:, None], p.shape[:2]))


def fan(line, out, ground, along, step):
    """The end of a strip on level ground (beside the loop's ramps and the drawbridge): the gravel runs out in lobes and thins into the soil. line: the strip's last row of points,
    out: the way on, along: metres along the road there, step: whether they grow that way (1) or fall (-1)."""
    aside = (line[-1] - line[1]) * (1, 0, 1)
    aside /= np.linalg.norm(aside)
    d = np.concatenate([np.array([-0.16, 0.0]), np.linspace(0.15, STRIP, 17), STRIP + np.array([0.06, 0.15, 0.30, 0.50, 0.80, 1.15, 1.6])])
    away = np.array([0.0, 0.10, 0.20, 0.32, 0.45, 0.60, 0.76, 0.94, 1.14, 1.36, 1.60, 1.86, 2.16, 2.5, 3.0, 3.6])
    away[1:] = np.abs(np.round((along + step * away[1:]) / FINE) * FINE - along)      # rows whose coordinate Nanite keeps, as in rilled()
    top = np.stack([np.interp(d, COLUMNS, line[:, k]) for k in range(3)], 1) + aside * np.maximum(d - STRIP, 0.0)[:, None]
    p = top[None] + out * away[:, None, None]
    x, z = p[..., 0], p[..., 2]
    # How far each part runs on level before it falls: tongues of a stride, no two alike.
    tongue = 0.75 * even(-0.45, 0.75, waves(61, x[:1] / 1.0, z[:1] / 1.0) + 0.45 * waves(62, x[:1] / 0.37, z[:1] / 0.37))
    fallen = np.maximum(away[:, None] - tongue, 0.0)
    over = np.maximum(d - STRIP, 0.0)
    uneven = 0.035 * waves(77, x / 0.5, z / 0.5)
    y = top[None, :, 1] - 0.27 * fallen ** 2 / (fallen + 0.30) - 0.55 * over ** 2 / (over + 0.10) + uneven * np.maximum(np.minimum(over / 0.3, 1.0), even(0.0, 0.4, away)[:, None])
    p[..., 1] = np.maximum(y, ground(p[..., [0, 2]].reshape(-1, 2)).reshape(x.shape) - 0.06)
    p[0, :len(d) - 7, 1] = top[:len(d) - 7, 1]
    # Past the end the shader is told of a place further out than it is: there it draws the soil that the ground draws too (road_shaders.py Outside), and the fan has no end to be seen.
    out_of = d + 1.5 * even(0.0, 0.9, away[:, None])
    return finish(p, out_of / STRIP, along + step * np.broadcast_to(away[:, None], x.shape))


def banks(name, made, ground, laid):
    """The slopes at the ends of a strip that stand in the air: the export cuts it off flat where a bridge begins, up to 0.7 m over the ground and in one place
    a metre short of the deck, and even a step of 5 cm throws half a metre of shadow in a low sun. laid: every strip's points; an end that another strip carries on is none.
    One part of a mesh for each: the end's own row of points carried on level to the deck, then falling as loose gravel lies and a hand's breadth into the ground at its foot."""
    from road_fork import grid, tangents, unit
    edge = made["position"].reshape(-1, len(COLUMNS), 3)                            # every quad's two ends, first and last by turns
    key = [tuple(k) for k in np.round(edge[:, [1, -1]][..., [0, 2]], 2).reshape(len(edge), 4)]
    count = {}
    for k in key:
        count[k] = count.get(k, 0) + 1
    for i in (i for i, k in enumerate(key) if count[k] == 1):
        line, inner = edge[i], edge[i ^ 1]
        out = (line - inner).mean(0) * (1, 0, 1)
        out /= np.linalg.norm(out)
        past = line + out * 0.6
        if (line[1:, 1] - ground(past[1:, [0, 2]])).max() < 0.02 or np.linalg.norm(laid[:, [0, 2]] - past[3, [0, 2]], axis=1).min() < 0.55:
            continue
        quad, end = divmod(i, 2)
        along = made["uv0"][quad, end, 0, 1]
        level = max((abs(along - s) + 0.06 for s in DECKS.get(name, ()) if 0.1 < abs(along - s) < 1.5), default=0.0)
        step = np.sign(made["uv0"][quad, end, 0, 1] - made["uv0"][quad, 1 - end, 0, 1])
        if level == 0.0 and (line[1:4, 1] - ground((line + out * 4.5)[1:4][:, [0, 2]])).mean() < 0.45:
            yield dict(fan(line, out, ground, along, step), shaped="fan")
            print(f"  a fan at ({line[2, 0]:.1f}, {line[2, 2]:.1f}), {(line[:, 1] - ground(past[:, [0, 2]])).max():.2f} m high")
            continue
        away = np.array([0.0, 0.06, 0.16, 0.32, 0.55, 0.85, 1.2, 1.6, 2.1])         # metres past the end, or past the level piece
        p = line[None] + out * (away + level)[:, None, None]
        p[0] = line
        x, z = p[..., 0], p[..., 2]
        wander = 0.05 * np.sin(2.9 * x + 1.7 * z) + 0.03 * np.sin(7.3 * z - 5.1 * x + 1.0)
        fall = 0.66 * away[:, None] ** 2 / (away[:, None] + 0.18) * (1.0 + wander * np.minimum(away[:, None], 1.0) * 3.0)
        p[..., 1] = line[None, :, 1] - fall
        foot = ground(p[..., [0, 2]].reshape(-1, 2)).reshape(x.shape) - 0.08
        p[..., 1] = np.where(away[:, None] > 0.2, np.maximum(p[..., 1], foot), p[..., 1])
        along, across = np.gradient(p, axis=0), np.gradient(p, axis=1)
        normal = unit(np.cross(along, across).reshape(-1, 3))
        normal *= np.where(normal[:, 1:2] < 0, -1.0, 1.0)
        u = np.broadcast_to(made["uv0"][quad, end, :, 0], x.shape)
        v = made["uv0"][quad, end, :, 1][None] + step * np.where(away > 0, away + level, 0.0)[:, None]
        points = p.reshape(-1, 3)
        ahead = np.broadcast_to(out * step, points.shape)
        yield dict(position=points, index=grid(len(away), len(COLUMNS), points), material="W_Road_Shoulder", normal=normal, tangent=tangents(normal, ahead),
                   colour=np.ones((len(points), 4)), uv0=np.stack([u, v], -1).reshape(-1, 2), shaped="bank")
        print(f"  a bank at ({line[2, 0]:.1f}, {line[2, 2]:.1f}), {(line[:, 1] - ground(past[:, [0, 2]])).max():.2f} m high, {level:.2f} m level before it")


def main():
    from road_fork import Track, grid, tangents                                    # it builds on this file's reader
    source, terrain, out = sys.argv[1:4]
    track, earth = Track(source, terrain), Ground(terrain)
    doc, accessor = track.doc, track.accessor
    parents = {c: i for i, n in enumerate(doc["nodes"]) for c in n.get("children", ())}
    writer, strips = Writer(), []
    for number, node in enumerate(doc["nodes"]):
        if not node.get("name", "").startswith("Shoulder-"):
            continue
        up = number
        while up is not None:
            if any(k in doc["nodes"][up] for k in ("matrix", "rotation", "scale", "translation")):
                raise SystemExit(f"{node['name']}: {doc['nodes'][up].get('name')} has a transform of its own")
            up = parents.get(up)
        parts = []
        for primitive in doc["meshes"][node["mesh"]]["primitives"]:
            have = primitive["attributes"]
            index = accessor(primitive["indices"]).astype(np.int64).reshape(-1) if "indices" in primitive else np.arange(doc["accessors"][have["POSITION"]]["count"])
            read = {k: accessor(have[a]).astype(np.float64)[index] for k, a in (("position", "POSITION"), ("normal", "NORMAL"), ("tangent", "TANGENT"), ("colour", "COLOR_0"), ("uv0", "TEXCOORD_0"))}
            quads = len(index) // 6
            uv = read["uv0"].reshape(quads, 6, 2)
            near, first = uv[..., 0] < 0.5, uv[..., 1] < uv[..., 1].mean(1, keepdims=True)
            row = np.arange(quads)
            corner = {(a, b): np.argmax((near == a) & (first == b), 1) for a in (True, False) for b in (True, False)}
            assert all(((near == a) & (first == b)).any(1).all() for a, b in corner), node["name"]
            made = {}
            for key, values in read.items():
                v = values.reshape(quads, 6, -1)
                ends = []
                for b in (True, False):
                    inner, outer = v[row, corner[True, b]], v[row, corner[False, b]]
                    t = (COLUMNS / STRIP)[None, :, None]
                    ends.append(inner[:, None] + (outer - inner)[:, None] * t)
                made[key] = np.stack(ends, 1)                                   # quad, end along the road, column, values
            side, name = track.side(node["name"][9:]), node["name"][9:]
            if side is not None:
                strip, keep = track.strips[name], np.ones(quads, bool)
                for j in track.junctions:
                    here = np.nonzero(j.within(side, made["uv0"][:, :, 0, 1].mean(1), j.verge[side]))[0]
                    x, _ = strip.place(made["position"][here].mean((1, 2))[:, [0, 2]], j.search(side))
                    keep[here[x * -side > 0.0]] = False
                    for p in filter(None, (j.gravel(side), j.missing(side))):
                        ahead = np.repeat(np.stack([strip.ahead[p["rows"], 0], np.zeros(len(p["rows"])), strip.ahead[p["rows"], 1]], 1), len(COLUMNS), 0)
                        parts.append(dict(position=p["points"], index=grid(len(p["rows"]), len(COLUMNS), p["points"]), material="W_Road_Shoulder", normal=p["normal"],
                                          tangent=tangents(p["normal"], ahead), colour=np.ones((len(p["points"]), 4)), uv0=np.stack([p["u"], p["along"]], 1)))
                made = {key: v[keep] for key, v in made.items()}
                quads = int(keep.sum())
            made["position"][:, :, 0, 1] -= UNDER
            made["colour"] = np.clip(made["colour"], 0.0, 1.0)
            for key in ("normal", "tangent"):
                made[key][..., :3] /= np.maximum(np.linalg.norm(made[key][..., :3], axis=-1, keepdims=True), 1e-9)
            if made["tangent"].shape[-1] == 4:
                made["tangent"][..., 3] = np.sign(made["tangent"][..., 3])
            taken = [np.zeros(0, int)]
            for q in runs(made):
                rows, along = rows_of(made, q)
                across = rows[:, -1] - rows[:, 1]
                steep = np.abs(across[:, 1]) / np.linalg.norm(across[:, [0, 2]], axis=1) > STEEP[0]
                steep = np.flatnonzero(steep[1:] | steep[:-1])
                for part in np.split(steep, np.flatnonzero(np.diff(steep) > 1) + 1) if len(steep) else ():
                    parts.append(dict(rilled(made, q[part], earth, 1000 + int(along[part[0]])), shaped="slope"))
                    taken.append(q[part])
                    print(f"  rills from {along[part[0]]:.0f} to {along[part[-1] + 1]:.0f} m on the {'outer' if across[part, 1].mean() > 0 else 'inner'} side")
            taken = np.concatenate(taken)
            flat = np.setdiff1d(np.arange(quads), taken)
            n = len(COLUMNS)
            c = np.arange(n - 1)
            cells = np.concatenate([np.stack([c, c + n, c + n + 1], 1), np.stack([c, c + n + 1, c + 1], 1)])
            faces = (cells[None] + (np.arange(len(flat)) * 2 * n)[:, None, None]).reshape(-1, 3)
            p = made["position"][flat].reshape(-1, 3)
            turn = np.cross(p[faces[:, 1]] - p[faces[:, 0]], p[faces[:, 2]] - p[faces[:, 0]])[:, 1] < 0
            faces[turn] = faces[turn][:, ::-1]
            parts.append(dict(position=p, index=faces, material="W_Road_Shoulder", **{k: v[flat].reshape(-1, v.shape[-1]) for k, v in made.items() if k != "position"}))
            strips.append((node["name"], parts, made, taken))
    laid = np.concatenate([q["position"] for parts in {id(p): p for _, p, _, _ in strips}.values() for q in parts])
    for name, parts, made, taken in strips:
        parts.extend(list(banks(name[9:], made, track.junctions[0].ground, laid)))
        parts.extend(dict(q, shaped="apron") for q in aprons(made, earth, taken))
    # What is not flat, for the makers that set things on it: points, normals, metres along the road and out from the asphalt, and which kind of piece each point belongs to.
    kinds = ("slope", "apron", "fan", "bank")
    shaped = [(kinds.index(q["shaped"]), q) for _, parts, _, _ in strips for q in parts if "shaped" in q]
    np.savez_compressed(os.path.join(os.path.dirname(os.path.abspath(out)), "shaped.npz"), kinds=kinds, kind=np.concatenate([np.full(len(q["position"]), k, np.uint8) for k, q in shaped]),
                        part=np.concatenate([np.full(len(q["position"]), i, np.uint16) for i, (_, q) in enumerate(shaped)]),
                        **{key: np.concatenate([q[name] for _, q in shaped]).astype(np.float32) for key, name in (("points", "position"), ("normals", "normal"), ("place", "uv0"))})
    for name, parts in {name: parts for name, parts, _, _ in strips}.items():
        writer.mesh(name, parts)
        print(f"{name}: {sum(len(q['index']) for q in parts)} triangles")
    writer.save(out)


if __name__ == "__main__":
    main()
