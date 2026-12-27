"""The far land's meshes: fine where the player sees them, coarse elsewhere, in tiles, without a crack.

Usage: python -I range_mesh.py canopy        work/drawn4.npy: the land with its walls' upright fins smoothed and the woods' rough roof on it
       python -I range_mesh.py mesh          Import/World/Range/range_<nn>.glb and range.json

The cells form a balanced quadtree from 128 m (nobody sees it) down to 4 m (hills and woods within 7 km, rock faces within 12), 8 m for the range's faces; a cell
beside finer ones is drawn as a fan through their corners, so all edges are shared; each tile's border also hangs down as a skirt. The inner edge follows the
border of the game's own ground vertex by vertex and goes on under it for one cell. Beyond the square, out to 65 km, 128 to 512 m cells of the coarse model.
Vertex colour: R the sky's share (ambient occlusion), G how much is wood, B June's snow, whose edge is where it passes one half (range_photo.py learns it from photographs; without its june.npz how
much is snow in the aerial picture), A how far the picture of the range from the valley holds there (range_photo.py): the circuit's middle sees the place, and not too much aslant.
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from range_colour import *
from range_land import N, STEP, outside
from plan import noise
import glb

LEVELS = (128, 64, 32, 16, 8, 4)
INNER = 3056                                      # the land goes on under the game's ground to here
LIMIT = 420_000                                   # triangles a tile, about
LIFT = {"rock": 0.52, "wood": 1.04, "open": 1.5, "flat": 6.0}  # how large a cell may look, in pixels of the driver's picture (0.81 mrad), by what it shows
PIXEL = 0.81e-3
BROAD = 28.0                                      # metres to each side over which a slope of the valley picture is lit as one


def seen_cells():
    """On 16 m cells: whether a cell is seen from the road (with two cells' margin), from how near, and whether it would be without the game's hills."""
    v = np.load(os.path.join(WORK, "view.npz"))
    count, near = v["count"], v["near"]
    seen = ndimage.binary_dilation(count > 0, iterations=2)
    near = ndimage.minimum_filter(near, 5)
    return seen, near, ndimage.binary_dilation(v["open"] > 0, iterations=2)


def canopy():
    t0 = time.time()
    land = np.load(os.path.join(WORK, "land4.npy"), mmap_mode="r")
    drawn = np.lib.format.open_memmap(os.path.join(WORK, "drawn4.npy"), "w+", np.float32, (N, N))
    seen, _, _ = seen_cells()
    kind = np.load(os.path.join(WORK, "class.npy"), mmap_mode="r")
    rng = np.random.default_rng(11)
    tall = noise((N // 8 + 2,) * 2, 5.0, rng, 3)                                  # stands of other heights, features of 160 m
    photos = {k: Aerial(k) for k in ("near", "far")}
    block, margin, done = 512, 12, 0
    for r in range(0, N, block):
        for c in range(0, N, block):
            r1, c1 = min(r + block, N), min(c + block, N)
            piece = np.asarray(land[r:r1, c:c1]).copy()
            # Walls: a grid of heights can only draw a wall's roughness as upright fins; they are smoothed along the level lines, the ledges stay.
            a, b = max(r - 12, 0), max(c - 12, 0)
            wide = np.array(land[a:min(r1 + 12, N), b:min(c1 + 12, N)], np.float32)
            low = ndimage.gaussian_filter(wide, 2.0)
            gz, gx = np.gradient(low, 4.0)
            steep = np.hypot(gx, gz)
            if steep.max() > 1.0:
                wide = along_contours(wide, gx, gz, 0.85 * smooth(1.0, 1.9, steep).astype(np.float32), 1.5, np.empty_like(wide))
                piece = wide[r - a:r - a + r1 - r, c - b:c - b + c1 - c].copy()
            s = seen[r // 4:(r1 + 3) // 4, c // 4:(c1 + 3) // 4]
            if s.any() and (np.asarray(kind[r // 2:(r1 + 1) // 2, c // 2:(c1 + 1) // 2, 2]) > 60).any():
                z = (np.arange(r - margin, r1 + margin)) * 4.0 - SIDE
                x = (np.arange(c - margin, c1 + margin)) * 4.0 - SIDE
                close = x[0] > NEAR[0] and x[-1] < NEAR[1] and z[0] > NEAR[2] and z[-1] < NEAR[3]
                photo, known, _ = photos["near" if close else "far"].sample(x, z)
                lum = np.where(known, photo @ np.array([0.3, 0.6, 0.1], np.float32), 0.05) + 0.004
                few, many = ndimage.gaussian_filter(lum, 1.1), ndimage.gaussian_filter(lum, 4.0)
                wood = cells("class", x, z)[..., 2] / 255.0
                trees = smooth(0.25, 0.60, wood) * smooth(0.115, 0.065, few)
                crown = np.clip(0.58 + 0.85 * np.log(lum / many), 0.08, 1.15)
                X, Z = np.meshgrid(x, z)
                far, _, _ = outside(X, Z)
                stand = tall[np.clip((np.arange(r - margin, r1 + margin)) // 8, 0, tall.shape[0] - 1)][:, np.clip((np.arange(c - margin, c1 + margin)) // 8, 0, tall.shape[1] - 1)]
                roof = trees * crown * (13.0 + 2.6 * stand) * smooth(250.0, 900.0, far)
                roof = roof[margin:-margin, margin:-margin]
                roof = roof * (0.45 + 0.55 * smooth(1250.0, 950.0, piece))          # shorter towards the timber line
                piece += roof.astype(np.float32)
                done += 1
            drawn[r:r1, c:c1] = piece
    drawn.flush()
    print(f"canopy over {done} blocks, {time.time() - t0:.0f} s")


# ---- the quadtree --------------------------------------------------------------------------------------------------------

def wanted_sizes():
    """The largest cell allowed, metres, on 16 m cells."""
    seen, near, bare = seen_cells()
    m = len(seen)
    kind = np.load(os.path.join(WORK, "class.npy"), mmap_mode="r")
    pooled = lambda k: np.asarray(kind[..., k]).reshape(m, 2, m, 2).max((1, 3)) / 255.0
    gx, gz = np.asarray(load("gx")), np.asarray(load("gz"))
    steep = np.hypot(gx, gz).reshape(m, 2, m, 2).mean((1, 3))
    lift = np.full((m, m), LIFT["open"], np.float32)
    # The valley's sagebrush flats, which the open plain in front of them (TerrainField.Openness) lets be seen from its edge on: as good as level, they need no fine cells.
    lift[(np.hypot(gx, gz).reshape(m, 2, m, 2).max((1, 3)) < 0.15) & (pooled(2) < 0.25)] = LIFT["flat"]
    lift[steep > 0.55] = LIFT["rock"]
    lift[pooled(2) > 0.4] = np.minimum(lift[pooled(2) > 0.4], LIFT["wood"])
    size = np.where(seen, np.clip(near * PIXEL * lift, 4.0, 24.0), np.where(bare, 32.0, 1e3))
    return size


def quadtree(size, half, levels, base):
    """size: the largest cell allowed on squares of `base` metres. Returns per level which cells are split, neighbours one level apart at most."""
    split = {}
    for k in range(len(levels) - 2, -1, -1):
        cell, child = levels[k], levels[k + 1]
        count = 2 * half // cell
        if cell >= base:
            pool = cell // base
            least = size.reshape(count, pool, count, pool).min((1, 3))
        else:
            least = np.repeat(np.repeat(size, base // cell, 0), base // cell, 1)
        # A cell is split when it may not be drawn at its own size: up to 1.42 times the wish is let pass.
        want = least < cell / 1.42
        if k + 1 in split:
            s = ndimage.binary_dilation(split[k + 1], np.ones((3, 3), bool))
            want |= s.reshape(count, 2, count, 2).any((1, 3))
        split[k] = want
    return split


def leaves(split, half, levels, hole):
    """All cells drawn: per level (rows, columns, the four flags of finer neighbours north, east, south, west)."""
    count = 2 * half // levels[0]
    exists = np.ones((count, count), bool)
    out = []
    for k, cell in enumerate(levels):
        s = split.get(k, np.zeros_like(exists)) & exists
        r, c = np.nonzero(exists & ~s)
        x0, z0 = c * cell - half, r * cell - half
        inside = (np.maximum(np.abs(x0), np.abs(x0 + cell)) <= hole) & (np.maximum(np.abs(z0), np.abs(z0 + cell)) <= hole)
        r, c = r[~inside], c[~inside]
        p = np.pad(s, 1)
        flags = np.stack([p[r, c + 1], p[r + 1, c + 2], p[r + 2, c + 1], p[r + 1, c]], 1)
        out.append((r.astype(np.int32), c.astype(np.int32), flags))
        if k + 1 < len(levels):
            exists = np.repeat(np.repeat(s, 2, 0), 2, 1)
    return out


def triangles_of(leaf, cell, half):
    """Triangles over integer metres, facing up; the diagonal alternates."""
    r, c, flags = leaf
    x0, z0 = c.astype(np.int64) * cell - half, r.astype(np.int64) * cell - half
    fan = flags.any(1)
    at = lambda m, dx, dz: np.stack([x0[m] + dx, z0[m] + dz], 1)
    out = []
    odd = ~fan & (((r + c) & 1) == 1)
    even = ~fan & ~odd
    for m, q in ((even, ((0, 0), (0, cell), (cell, cell), (cell, 0))), (odd, ((cell, 0), (0, 0), (0, cell), (cell, cell)))):
        p = [at(m, *v) for v in q]
        out += [np.stack([p[0], p[1], p[2]], 1), np.stack([p[0], p[2], p[3]], 1)]
    h = cell // 2
    for k, (first, mid, last) in enumerate((((0, 0), (h, 0), (cell, 0)), ((cell, 0), (cell, h), (cell, cell)), ((cell, cell), (h, cell), (0, cell)), ((0, cell), (0, h), (0, 0)))):
        m = fan & flags[:, k]
        out += [np.stack([at(m, h, h), at(m, *mid), at(m, *first)], 1), np.stack([at(m, h, h), at(m, *last), at(m, *mid)], 1)]
        m = fan & ~flags[:, k]
        out.append(np.stack([at(m, h, h), at(m, *last), at(m, *first)], 1))
    return np.concatenate(out)


def cut(found, half, levels, sides, limit, near, few=6000):
    """Tiles: squares halved until each holds few enough triangles and none with more than `few` lies across the border of the rectangle `near`. Yields (x0, z0, side, [(level, picked leaves)])."""
    centre = [(np.stack([(c + 0.5) * cell - half, (r + 0.5) * cell - half], 1), 2 + 2 * f.sum(1)) for (r, c, f), cell in zip(found, levels)]

    def straddles(x0, z0, side):
        x1, z1 = x0 + side, z0 + side
        return x0 < near[1] and x1 > near[0] and z0 < near[3] and z1 > near[2] and not (x0 >= near[0] and x1 <= near[1] and z0 >= near[2] and z1 <= near[3])

    def walk(x0, z0, side, picks):
        inside = []
        total = 0
        for (p, n), q in zip(centre, picks):
            m = q[(p[q, 0] >= x0) & (p[q, 0] < x0 + side) & (p[q, 1] >= z0) & (p[q, 1] < z0 + side)]
            inside.append(m)
            total += int(n[m].sum())
        if not total:
            return
        if side > sides[1] and (total > limit or (near is not None and total > few and straddles(x0, z0, side))):
            for dz in (0, side // 2):
                for dx in (0, side // 2):
                    yield from walk(x0 + dx, z0 + dz, side // 2, inside)
        else:
            yield x0, z0, side, inside

    start = [np.arange(len(p)) for p, _ in centre]
    for z0 in range(-half, half, sides[0]):
        for x0 in range(-half, half, sides[0]):
            yield from walk(x0, z0, sides[0], start)


class Files:
    """Tiles written to several .glb files of a handy size."""

    def __init__(self, stem, most=110e6):
        self.stem, self.most, self.writer, self.number, self.tiles, self.names = stem, most, glb.Writer(), 0, [], []

    def add(self, entry, part):
        part["index"] = part["index"].astype(np.uint32)
        self.writer.mesh(entry["name"], [part])
        entry["file"] = f"{self.stem}_{self.number:02d}.glb"
        self.tiles.append(entry)
        if self.writer.size > self.most:
            self.close()

    def close(self):
        if self.writer.size:
            name = f"{self.stem}_{self.number:02d}.glb"
            self.writer.save(os.path.join(OUT, name))
            self.names.append(name)
            print(f"  {name}: {os.path.getsize(os.path.join(OUT, name)) / 1e6:.0f} MB", flush=True)
            self.writer, self.number = glb.Writer(), self.number + 1


def inner_strip():
    """The game's ground along its border and one cell inside it, read from its mesh: heights every 16 m, NaN farther in."""
    import struct
    folder = os.path.join(WORLD, "Terrain")
    with open(os.path.join(folder, "ground.glb"), "rb") as f:
        head = f.read(20)
        doc = json.loads(f.read(struct.unpack_from("<I", head, 12)[0]))
        f.read(8)
        start = f.tell()
        centres = {t["name"]: np.array(t["centre"]) for t in json.load(open(os.path.join(folder, "ground.json")))["tiles"]}
        table = np.full((385, 385), np.nan)                 # [south, east] every 16 m
        for mesh in doc["meshes"]:
            centre = centres[mesh["name"]]
            if np.abs(centre[[0, 2]]).max() < GROUND_HALF - 800:
                continue
            a = doc["accessors"][mesh["primitives"][0]["attributes"]["POSITION"]]
            v = doc["bufferViews"][a["bufferView"]]
            f.seek(start + v["byteOffset"])
            p = np.frombuffer(f.read(v["byteLength"]), np.float32).reshape(-1, 3) + centre
            p = p[np.abs(p[:, [0, 2]]).max(1) > INNER - 0.5]
            i, j = (p[:, 2] + 3072) / 16, (p[:, 0] + 3072) / 16
            whole = (np.abs(i - np.round(i)) < 0.01) & (np.abs(j - np.round(j)) < 0.01)
            i, j = np.round(i[whole]).astype(int), np.round(j[whole]).astype(int)
            # A tile's skirt hangs under its border: the upper vertex is the ground.
            table[i, j] = np.fmax(table[i, j], -1e9)
            np.maximum.at(table, (i, j), p[whole, 1])
    return table


class Valley:
    """What the circuit's middle sees of the drawn land, and its slopes in broad.

    The photographs in the valley picture bring the shades of every ledge and crack with them. A slope that has them takes its light from its broad form alone, or each ledge would be lit twice and
    in two ways: the rock looked kneaded.
    """

    def __init__(self, field):
        self.eye = VALLEY["eye"]
        self.a0, self.a1 = np.radians(VALLEY["azimuth"])
        self.h0, self.h1 = np.radians(VALLEY["holds"])
        self.first, self.step = float(INNER), 8.0
        # By azimuth and distance the steepest sight so far: what lies lower is hidden.
        azimuth = self.a0 + (np.arange(6144) + 0.5) / 6144 * (self.a1 - self.a0)
        reach = np.arange(self.first, 34700.0, self.step, np.float32)
        self.steepest = np.empty((len(azimuth), len(reach)), np.float32)
        for k in range(0, len(azimuth), 512):
            a = azimuth[k:k + 512, None].astype(np.float32)
            x, z = self.eye[0] + np.cos(a) * reach, self.eye[2] + np.sin(a) * reach
            inside = (np.abs(x) < SIDE - 8) & (np.abs(z) < SIDE - 8)
            y = ndimage.map_coordinates(field, [(np.clip(z, -SIDE, SIDE) + SIDE) / STEP, (np.clip(x, -SIDE, SIDE) + SIDE) / STEP], order=1, mode="nearest")
            self.steepest[k:k + 512] = np.maximum.accumulate(np.where(inside, (y - self.eye[1]) / reach, -1.0), 1)
        self.broad = ndimage.gaussian_filter(field[::2, ::2], BROAD / 8.0, truncate=3.0)

    def slopes(self, ix, iz):
        r, c = (iz + SIDE) / 8.0, (ix + SIDE) / 8.0
        at = lambda a, b: ndimage.map_coordinates(self.broad, [r + a, c + b], order=1, mode="nearest").astype(np.float64)
        return (at(0, 1) - at(0, -1)) / 16.0, (at(1, 0) - at(-1, 0)) / 16.0

    def share(self, ix, iz, y, gx, gz):
        """0 to 1. A place a few metres under the sight still counts, so that no triangle of a ridge's rim falls short of it."""
        x, z = ix - self.eye[0], iz - self.eye[2]
        run = np.maximum(np.hypot(x, z), 1.0)
        a, rise = np.arctan2(z, x), (y - self.eye[1]) / run
        n, m = self.steepest.shape
        i, j = np.clip((a - self.a0) / (self.a1 - self.a0) * n, 0, n - 1).astype(int), ((run - 20.0 - self.first) / self.step).astype(int)
        before = np.where(j >= 0, self.steepest[i, np.clip(j, 0, m - 1)], -1.0)
        seen = smooth(-14.0, -5.0, (rise - before) * run)
        # How squarely: the slope's normal against the line to the eye.
        square = (gx * x + gz * z - (y - self.eye[1])) / np.sqrt(gx * gx + gz * gz + 1.0) / np.hypot(run, y - self.eye[1])
        edge = np.radians(3.0)
        return seen * smooth(0.03, 0.11, square) * smooth(0.0, edge, a - self.h0) * smooth(0.0, edge, self.h1 - a) * (run > GROUND_HALF + 200.0)


def june(which, ix, iz, snow, kept={}):
    """June's snow at the nodes, one half at its edge; the aerial picture's own beyond the range and where there is no june.npz (read once: kept)."""
    path = os.path.join(WORK, "june.npz")
    if not os.path.exists(path):
        return snow
    if not kept:
        kept.update(np.load(path))
    x0, z0 = kept[which + "_at"]
    score = kept[which]
    r, c = (iz - z0) / 8.0, (ix - x0) / 8.0
    inside = (r >= 0) & (c >= 0) & (r <= score.shape[0] - 1) & (c <= score.shape[1] - 1)
    return np.where(inside, ndimage.map_coordinates(score, [r, c], np.float32, order=1, mode="nearest") / 255.0, snow)


def tile_mesh(x0, z0, side, picks, found, levels, half, height, attributes, material, hang):
    tri = np.concatenate([triangles_of(tuple(a[q] for a in leaf), cell, half) for leaf, cell, q in zip(found, levels, picks) if len(q)])
    width = 2 * half + 1
    key = (tri[..., 1] + half) * width + tri[..., 0] + half
    unique, index = np.unique(key.reshape(-1), return_inverse=True)
    ix, iz = (unique % width) - half, (unique // width) - half
    index = index.reshape(-1, 3)
    # Each vertex's own cell size: the smallest edge at it, for its slopes.
    span = np.abs(tri[:, [1, 2, 0]] - tri).max(-1).min(1)
    local = np.full(len(unique), 1 << 20, np.int64)
    np.minimum.at(local, index.reshape(-1), np.repeat(span, 3))
    y, normal, share = height(ix, iz, local)
    colour, uv = attributes(ix, iz)
    colour = np.column_stack([colour, share])
    position = np.stack([ix, y, iz], 1).astype(np.float64)
    centre = np.array([x0 + side / 2, round(float(y.mean()), 1), z0 + side / 2])
    edges = np.concatenate([index[:, [0, 1]], index[:, [1, 2]], index[:, [2, 0]]])
    code = np.sort(edges, 1) @ np.array([len(unique), 1])
    _, first, count = np.unique(code, return_index=True, return_counts=True)
    border = edges[first[count == 1]]
    rim = np.unique(border)
    lower = np.full(len(unique), -1)
    lower[rim] = len(unique) + np.arange(len(rim))
    p0, p1, q0, q1 = border[:, 0], border[:, 1], lower[border[:, 0]], lower[border[:, 1]]
    drop = np.maximum(hang, 0.75 * local[rim])
    points = np.concatenate([position, position[rim] - np.stack([np.zeros(len(rim)), drop, np.zeros(len(rim))], 1)]) - centre
    pick = np.concatenate([np.arange(len(unique)), rim])
    part = {"position": points, "normal": normal[pick], "uv0": uv[pick], "colour": colour[pick], "material": material,
            "index": np.concatenate([index, np.stack([q0, q1, p1], 1), np.stack([q0, p1, p0], 1)])}
    return centre, part, len(index)


def mesh():
    t0 = time.time()
    for name in os.listdir(OUT) if os.path.isdir(OUT) else []:
        if name.startswith("range_") and name.endswith(".glb"):
            os.remove(os.path.join(OUT, name))
    half = int(SQUARE)
    split = quadtree(wanted_sizes(), half, LEVELS, 16)
    # Along the ground's border the cells are 16 m or finer: its vertices are 16 m apart.
    for k in (2, 1, 0):
        cell = LEVELS[k]
        a = np.arange(2 * half // cell) * cell - half
        lo, hi = np.minimum(np.abs(a), np.abs(a + cell)), np.maximum(np.abs(a), np.abs(a + cell))
        reach = 3072 + 16 * 2 ** (2 - k)
        ring = (np.maximum(hi[:, None], hi[None]) > INNER) & (np.maximum(lo[:, None], lo[None]) < reach)
        split[k] |= ring
        if k + 1 in split and k < 2:
            s = ndimage.binary_dilation(split[k + 1], np.ones((3, 3), bool))
            split[k] |= s.reshape(len(a), 2, len(a), 2).any((1, 3))
    found = leaves(split, half, LEVELS, INNER)
    counts = {cell: len(f[0]) for f, cell in zip(found, LEVELS)}
    total = sum(int((2 + 2 * f[2].sum(1)).sum()) for f in found)
    print(f"cells {counts}, about {total / 1e6:.1f} M triangles, {time.time() - t0:.0f} s", flush=True)

    drawn = np.load(os.path.join(WORK, "drawn4.npy"), mmap_mode="r")
    field = np.array(drawn)
    strip = inner_strip()
    bare = np.array(np.load(os.path.join(WORK, "land4.npy"), mmap_mode="r"))
    valley = Valley(field)
    print(f"  the sight from the valley, {time.time() - t0:.0f} s", flush=True)
    sky = np.array(load("sky"))
    kind = np.array(np.load(os.path.join(WORK, "class.npy")))
    limit = half // STEP * 2

    def height(ix, iz, local):
        """Heights and normals of the nodes; on the border of the game's ground on its edges, whose corners are 16 m apart, and under it a little lower than it."""
        r, c = (iz + half) // STEP, (ix + half) // STEP
        y = field[r, c].astype(np.float64)
        d = np.clip(local // STEP, 1, 32)
        at = lambda a, b: field[np.clip(a, 0, limit), np.clip(b, 0, limit)].astype(np.float64)
        gx = (at(r, c + d) - at(r, c - d)) / (2.0 * STEP * d)
        gz = (at(r + d, c) - at(r - d, c)) / (2.0 * STEP * d)
        # The woods' roof is for their outline. In the light its crowns, each turned another way, were crumpled hide where a photograph has one even dark mass in broad folds: a wood takes its light from the
        # slope it stands on, a sixth of it from the roof.
        k, e = kind[np.clip(r // 2, 0, M - 1), np.clip(c // 2, 0, M - 1), 2] / 255.0 * 0.84, np.maximum(d, 5)
        on = lambda a, b: bare[np.clip(a, 0, limit), np.clip(b, 0, limit)].astype(np.float64)
        gx += k * ((on(r, c + e) - on(r, c - e)) / (2.0 * STEP * e) - gx)
        gz += k * ((on(r + e, c) - on(r - e, c)) / (2.0 * STEP * e) - gz)
        wide_x, wide_z = valley.slopes(ix, iz)
        share = valley.share(ix, iz, y, wide_x, wide_z)
        gx += share * (wide_x - gx)
        gz += share * (wide_z - gz)
        under = (np.maximum(np.abs(ix), np.abs(iz)) <= GROUND_HALF)
        gx[under] = gz[under] = 0.0
        if under.any():
            u, v = (ix[under] + 3072) / 16.0, (iz[under] + 3072) / 16.0
            a, b = np.minimum(u.astype(int), 383), np.minimum(v.astype(int), 383)
            fu, fv = u - a, v - b
            pick = lambda i, j, w: np.where(w > 1e-9, np.nan_to_num(strip[i, j]) * w, 0.0)
            own = pick(b, a, (1 - fu) * (1 - fv)) + pick(b, a + 1, fu * (1 - fv)) + pick(b + 1, a, (1 - fu) * fv) + pick(b + 1, a + 1, fu * fv)
            y[under] = own - 0.6 * (GROUND_HALF - np.maximum(np.abs(ix[under]), np.abs(iz[under]))) / 16.0
        n = np.stack([-gx, np.ones_like(gx), -gz], 1)
        return y, n / np.linalg.norm(n, axis=1, keepdims=True), share

    def attributes_for(slot):
        x0, z0, wide = (NEAR[0], NEAR[2], NEAR[1] - NEAR[0]) if slot == "W_Range_Near" else (-SQUARE, -SQUARE, 2 * SQUARE)

        def attributes(ix, iz):
            r, c = np.clip((iz + half) // 8, 0, M - 1), np.clip((ix + half) // 8, 0, M - 1)
            k = kind[r, c] / 255.0
            return np.stack([sky[r, c], k[:, 2], june("square", ix, iz, k[:, 0])], 1), np.stack([(ix - x0) / wide, (iz - z0) / wide], 1)

        return attributes

    files = Files("range")
    number = 0
    for x0, z0, side, picks in cut(found, half, LEVELS, (8192, 1024), LIMIT, NEAR):
        slot = "W_Range_Near" if x0 >= NEAR[0] and x0 + side <= NEAR[1] and z0 >= NEAR[2] and z0 + side <= NEAR[3] else "W_Range_Far"
        centre, part, count = tile_mesh(x0, z0, side, picks, found, LEVELS, half, height, attributes_for(slot), slot, 6.0)
        files.add({"name": f"Range_{number:03d}", "centre": [float(v) for v in centre], "size": side, "triangles": count, "material": slot}, part)
        number += 1
    print(f"{number} tiles of the square, {time.time() - t0:.0f} s", flush=True)
    del field, bare, sky, kind, valley

    number = horizon(files, number)
    files.close()
    tiles = files.tiles
    box = {"W_Range_Near": NEAR, "W_Range_Far": (-SQUARE, SQUARE, -SQUARE, SQUARE), "W_Range_North": NORTH, "W_Range_Horizon": (-65536.0, 65536.0, -65536.0, 65536.0)}
    json.dump({"axes": "metres, the game's own: x east, y up, z south; a tile's mesh lies about its centre", "files": files.names,
               "materials": {k: {"texture": k[2:].lower() + ".png", "covers_x0_x1_z0_z1": list(v)} for k, v in box.items()},
               "vertex_colour": "R sky share (ambient occlusion), G wood, B June's snow (its edge at one half), A the valley picture's share",
               "valley": {"texture": "range_valley.png", **VALLEY}, "triangles": sum(t["triangles"] for t in tiles), "cells": {str(k): v for k, v in counts.items()}, "tiles": tiles},
              open(os.path.join(OUT, "range.json"), "w"), indent=1)
    print(f"{len(tiles)} tiles, {sum(t['triangles'] for t in tiles) / 1e6:.2f} M triangles, {time.time() - t0:.0f} s")


def horizon(files, number):
    """The land from the square's edge to 65 km, coarse, on the real heights: its inner border takes the square's own. The range's northern end is as fine as range_north.py draws it."""
    f = np.load(os.path.join(WORK, "far.npz"))
    a, h = f["axis"], f["height"].astype(np.float64)
    far = 65536
    levels = (512, 256, 128, 64, 32, 16)
    # Seen from the road over the detailed land: one march from the middle of the circuit is enough at this distance.
    n = len(a)
    inner = np.load(os.path.join(WORK, "drawn4.npy"), mmap_mode="r")
    at = (far - int(SQUARE)) // 128
    h[at:n - at, at:n - at] = np.asarray(inner[::32, ::32])
    seen = np.zeros((n - 1, n - 1), bool)
    for ex, ey, ez in ((0.0, 10.0, 0.0), (500.0, 10.0, 400.0), (-500.0, 10.0, -300.0)):
        for k in range(8192):
            d = 2 * math.pi * k / 8192
            t = np.arange(150.0, 92000.0, 90.0)
            x, z = ex + math.cos(d) * t, ez + math.sin(d) * t
            ok = (np.abs(x) < far - 200) & (np.abs(z) < far - 200)
            x, z, tt = x[ok], z[ok], t[ok]
            r, c = (z + far) / 128, (x + far) / 128
            i, j = r.astype(int), c.astype(int)
            fr, fc = r - i, c - j
            y = (h[i, j] * (1 - fc) + h[i, j + 1] * fc) * (1 - fr) + (h[i + 1, j] * (1 - fc) + h[i + 1, j + 1] * fc) * fr
            s = (y - ey) / tt
            top = np.maximum.accumulate(s)
            m = s >= top - 0.0004
            seen[i[m], j[m]] = True
    seen = ndimage.binary_dilation(seen, iterations=2)
    size = np.where(seen, 128.0, 1e4)
    north = np.load(os.path.join(WORK, "north.npz"))
    nx, nz, nh, nsky, nsnow, nwood = (north[k] for k in ("x", "z", "h", "sky", "snow", "wood"))
    middle = a[:-1] + 64.0
    within = ((middle > NORTH[0]) & (middle < NORTH[1]))[None] & ((middle > NORTH[2]) & (middle < NORTH[3]))[:, None]
    size = np.where(within, np.where(seen, 16.0, 64.0), size)
    split = quadtree(size, far, levels, 128)
    # The first cells round the square are 128 m, as its border's nodes.
    for k, cell in ((1, 256), (0, 512)):
        b = np.arange(2 * far // cell) * cell - far
        lo, hi = np.minimum(np.abs(b), np.abs(b + cell)), np.maximum(np.abs(b), np.abs(b + cell))
        split[k] |= (np.maximum(hi[:, None], hi[None]) > SQUARE) & (np.maximum(lo[:, None], lo[None]) < SQUARE + 128 * 2 ** (1 - k))
        if k == 0:
            s = ndimage.binary_dilation(split[1], np.ones((3, 3), bool))
            split[0] |= s.reshape(len(b), 2, len(b), 2).any((1, 3))
    found = leaves(split, far, levels, int(SQUARE))
    print(f"  beyond the square: {100 * seen.mean():.1f} % seen, cells {[len(q[0]) for q in found]}", flush=True)
    snow, wood = far_classes()

    def height(ix, iz, local):
        r, c = (iz + far) // 128, (ix + far) // 128
        at_ = lambda p, q: h[np.clip(p, 0, n - 1), np.clip(q, 0, n - 1)]
        gx, gz = (at_(r, c + 1) - at_(r, c - 1)) / 256.0, (at_(r + 1, c) - at_(r - 1, c)) / 256.0
        y = h[r, c].copy()
        # Round the northern end the nodes are its own; those off the coarse grid lie all within its margin.
        m = (ix >= nx[0]) & (ix <= nx[-1]) & (iz >= SQUARE) & (iz <= nz[-1])
        assert (m | ((ix % 128 == 0) & (iz % 128 == 0))).all()
        i, j, d = ((iz[m] - nz[0]) // 8).astype(int), ((ix[m] - nx[0]) // 8).astype(int), np.clip(local[m] // 8, 2, 16)
        own = lambda p, q: nh[np.clip(p, 0, len(nz) - 1), np.clip(q, 0, len(nx) - 1)].astype(np.float64)
        y[m], gx[m], gz[m] = own(i, j), (own(i, j + d) - own(i, j - d)) / (16.0 * d), (own(i + d, j) - own(i - d, j)) / (16.0 * d)
        # On the square's edge its own nodes, or a crack would show the sky.
        edge = iz == int(SQUARE)
        y[edge] = np.asarray(inner[-1])[np.clip((ix[edge] + int(SQUARE)) // 4, 0, inner.shape[1] - 1)]
        v = np.stack([-gx, np.ones_like(gx), -gz], 1)
        return y, v / np.linalg.norm(v, axis=1, keepdims=True), np.zeros(len(ix))

    def attributes_of(slot):
        def attributes(ix, iz):
            k = snow.shape[0]
            r, c = np.clip((iz + far) * k // (2 * far), 0, k - 1), np.clip((ix + far) * k // (2 * far), 0, k - 1)
            if slot == "W_Range_Horizon":
                return np.stack([np.full(len(ix), 0.95), wood[r, c], snow[r, c]], 1), np.stack([(ix + far) / (2.0 * far), (iz + far) / (2.0 * far)], 1)
            u, v = (ix - NORTH[0]) / (NORTH[1] - NORTH[0]), (iz - NORTH[2]) / (NORTH[3] - NORTH[2])
            i, j = (np.clip((t * nsnow.shape[0]).astype(int), 0, nsnow.shape[0] - 1) for t in (v, u))
            p, q = np.clip(((iz - nz[0]) // 16).astype(int), 0, nsky.shape[0] - 1), np.clip(((ix - nx[0]) // 16).astype(int), 0, nsky.shape[1] - 1)
            return np.stack([nsky[p, q], nwood[i, j], june("north", ix, iz, nsnow[i, j])], 1), np.stack([u, v], 1)

        return attributes

    for x0, z0, side, picks in cut(found, far, levels, (32768, 1024), 200_000, NORTH, 0):
        slot = "W_Range_North" if x0 >= NORTH[0] and x0 + side <= NORTH[1] and z0 >= NORTH[2] and z0 + side <= NORTH[3] else "W_Range_Horizon"
        centre, part, count = tile_mesh(x0, z0, side, picks, found, levels, far, height, attributes_of(slot), slot, 20.0 if slot == "W_Range_North" else 60.0)
        files.add({"name": f"Range_{number:03d}", "centre": [float(v) for v in centre], "size": side, "triangles": count, "material": slot}, part)
        number += 1
    return number


def far_classes():
    """Snow and wood of the horizon's texture, from its colours."""
    Image.MAX_IMAGE_PIXELS = None
    a = to_linear(np.asarray(Image.open(os.path.join(OUT, "range_horizon.png")).resize((1024, 1024), Image.BOX)).astype(np.float32) / 255.0)
    v = a.mean(-1)
    return smooth(0.32, 0.5, v), smooth(0.055, 0.04, v)


if __name__ == "__main__":
    for what in sys.argv[1:]:
        canopy() if what == "canopy" else mesh()
