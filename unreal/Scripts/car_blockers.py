"""Dark sheets that close what a car model leaves open: the engine bay's floor, the bay behind its grille and the gaps round its bonnet and boot lid (0.90).

Many models have no engine and no underside. The sun then shone in round the bonnet and out on to the road, fine bright lines in the car's shadow, and through the grille the eye looked
into an empty, painted hull (the Renault 12). A real car has a radiator there and an engine over the road. The sheets lie only where the model is open: measured, not placed by hand.

The car's frame is that of its model: x right, y up, z back, metres. find(triangles, hubs, eye) returns {"floor": quads, "radiator": quads, "lid": quads, "wheels": quads}, arrays
(n, 4, 3), and the shares that were open.
"""
import numpy as np

CELL = 0.02
LID = 3            # cells of the lid's sheet, 6 cm
UNDER = 0.045      # how far under the skin the lid's sheet hangs


def points_on(triangles, step):
    """Points on every triangle, closer together than step."""
    out = []
    t = triangles
    while len(t):
        edges = np.linalg.norm(np.roll(t, -1, axis=1) - t, axis=2)
        done = edges.max(1) < step
        out += [t[done].mean(1), t[done][:, 0]]
        t, edges = t[~done], edges[~done]
        if not len(t):
            break
        k = edges.argmax(1)
        rows = np.arange(len(t))
        a, b, c = t[rows, k], t[rows, (k + 1) % 3], t[rows, (k + 2) % 3]
        m = (a + b) / 2
        t = np.concatenate([np.stack([a, m, c], 1), np.stack([m, b, c], 1)])
    return np.concatenate(out)


def nearest(points, u, v, depth, low, shape):
    """The least depth in every cell of a map: u, v the axes across it, low its corner."""
    i = np.floor((points[:, u] - low[0]) / CELL).astype(int)
    j = np.floor((points[:, v] - low[1]) / CELL).astype(int)
    ok = (i >= 0) & (j >= 0) & (i < shape[0]) & (j < shape[1])
    made = np.full(shape, np.inf)
    np.minimum.at(made, (i[ok], j[ok]), depth[ok])
    return made


def grow(mask, cells):
    for _ in range(cells):
        m = np.pad(mask, 1)
        mask = m[1:-1, 1:-1] | m[:-2, 1:-1] | m[2:, 1:-1] | m[1:-1, :-2] | m[1:-1, 2:]
    return mask


def runs(mask):
    """(row, first, last + 1) of every run of True along the second axis."""
    for i, row in enumerate(mask):
        edge = np.flatnonzero(np.diff(np.concatenate([[0], row.astype(int), [0]])))
        for a, b in edge.reshape(-1, 2):
            yield i, a, b


def soften(values, reach):
    """A running median over a row of numbers, the unknown ones filled in from their neighbours."""
    known = np.flatnonzero(np.isfinite(values))
    if not len(known):
        return None
    filled = np.interp(np.arange(len(values)), known, values[known])
    return np.array([np.median(filled[max(k - reach, 0):k + reach + 1]) for k in range(len(filled))])


def floor_sheet(lowest, top, x0, z0):
    """Under each step of the car's length lies its lower edge; the floor is open where no surface is within a hand of it."""
    nx, nz = lowest.shape
    sides = np.full(nz, np.nan)
    for k in range(nz):
        column = lowest[:, k][np.isfinite(lowest[:, k])]
        if len(column) > 8:
            sides[k] = np.quantile(column, 0.10)
    level = soften(sides, 6)
    level = np.maximum(level, np.quantile(level, 0.10) + 0.02) + 0.02
    body = np.isfinite(top) & (top > level[None, :] + 0.25)
    margin = int(0.10 / CELL)
    inside = np.zeros_like(body)
    inside[:, margin:-margin] = True
    # Behind the nose's own skin, too, which runs back at the sides and under the grille: there the sheet's front edge lay in the air as a black shard (the 458).
    for i, row in enumerate(np.isfinite(top)):
        inside[i, :(int(np.argmax(row)) if row.any() else 0) + margin] = False
    is_open = (lowest > level[None, :] + 0.13) & body & inside
    sheet = grow(is_open, 2) & body & inside
    quads = [[(x0 + i * CELL, level[a], z0 + a * CELL), (x0 + (i + 1) * CELL, level[a], z0 + a * CELL), (x0 + (i + 1) * CELL, level[b - 1], z0 + b * CELL), (x0 + i * CELL, level[b - 1], z0 + b * CELL)]
             for i, a, b in runs(sheet)] if is_open.sum() > 12 else []
    return quads, level, float(is_open.sum() / max(body.sum(), 1))


def radiator_sheet(points, top, level, x0, low, shape):
    """What the eye would meet from ahead at the height of the nose: open is where nothing follows the skin and the grille's bars for half a metre. The sheet follows the nose 20 cm
    behind it."""
    nx, ny = shape
    deep = points[:, 2] - low[2]
    first = nearest(points, 0, 1, deep, (x0, low[1]), shape)
    i, j = np.floor((points[:, 0] - x0) / CELL).astype(int), np.floor((points[:, 1] - low[1]) / CELL).astype(int)
    ok = (i >= 0) & (j >= 0) & (i < nx) & (j < ny)
    behind = np.zeros(len(points), bool)
    behind[ok] = deep[ok] > first[i[ok], j[ok]] + 0.075
    ahead = nearest(points[behind], 0, 1, deep[behind], (x0, low[1]), shape)
    y = low[1] + (np.arange(ny) + 0.5) * CELL
    front = np.where(first < 0.55, first, np.nan)
    stands = soften(np.array([np.nanmedian(row) if np.isfinite(row).sum() > 4 else np.nan for row in front]), 5) + 0.20
    k = np.clip((stands / CELL).astype(int), 2, top.shape[1] - 14)
    cover = np.array([top[c, k[c] - 2:k[c] + 10].min() for c in range(nx)])
    under = np.array([level[k[c] - 2:k[c] + 3].max() for c in range(nx)])
    room = (y[None, :] < cover[:, None] - 0.035) & (y[None, :] > under[:, None]) & np.isfinite(cover)[:, None]
    is_open = room & (first < 0.55) & (ahead > first + 0.50)
    sheet = grow(is_open, 4) & room & (first < stands[:, None])
    edge = np.concatenate([[stands[0]], (stands[1:] + stands[:-1]) / 2, [stands[-1]]]) + low[2]
    quads = [[(x0 + c * CELL, low[1] + a * CELL, edge[c]), (x0 + (c + 1) * CELL, low[1] + a * CELL, edge[c + 1]), (x0 + (c + 1) * CELL, low[1] + b * CELL, edge[c + 1]), (x0 + c * CELL, low[1] + b * CELL, edge[c])]
             for c, a, b in runs(sheet)] if is_open.sum() > 12 else []
    return quads, float(is_open.sum() / max(room.sum(), 1)), (first, ahead, is_open, room)


def lid_sheet(points, low, high, hubs, eye, level):
    """A sheet a hand's breadth inside the bonnet's and the boot lid's rims and under their skin, so that their gaps are dark as they are on a car."""
    from scipy import ndimage   # here, not above: the cabins' library loads this module in Blender, whose Python has no scipy
    half = max(abs(low[0]), high[0]) - 0.05
    nx, nz = int(2 * half / CELL) // LID * LID, int((high[2] - low[2]) / CELL) // LID * LID
    x0 = -nx * CELL / 2
    top = -nearest(points, 0, 2, -points[:, 1], (x0, low[2]), (nx, nz))
    # The lowest of each cell and its neighbours: over a wing's steep flank the sheet's corners still stood 5 cm out of the skin (458).
    top = np.where(np.isfinite(top), ndimage.minimum_filter(np.where(np.isfinite(top), top, 1e3), 3), top)
    coarse = top.reshape(nx // LID, LID, nz // LID, LID)
    whole = np.isfinite(coarse).all((1, 3))
    coarse = np.where(np.isfinite(coarse), coarse, -1e3)
    most, least = coarse.max((1, 3)), coarse.min((1, 3))
    z = low[2] + (np.arange(nz // LID) + 0.5) * LID * CELL
    # Over the front wheels' bay and behind the rear ones, and only what lies lower than the belt line: the cabin is not closed.
    bay = ((z > low[2] + 0.12) & (z < hubs[:2, 2].mean() + 0.30)) | ((z > hubs[2:, 2].mean() + 0.10) & (z < high[2] - 0.12))
    use = whole & (most - least < 0.10) & (most > np.median(level) + 0.30) & bay[None, :] & (most < eye[1] - 0.12)
    # Not out to its own rim: where the skin rolls away at an edge the sheet's corners came through it as black splinters (tailgates, a spoiler's foot).
    use &= ndimage.binary_erosion(ndimage.binary_fill_holes(use), np.ones((3, 3)))
    n, m = use.shape
    corner = np.full((n + 1, m + 1), np.inf)
    for di in (0, 1):
        for dj in (0, 1):
            corner[di:n + di, dj:m + dj] = np.minimum(corner[di:n + di, dj:m + dj], np.where(use, least, np.inf))
    corner -= UNDER
    step = LID * CELL
    return [[(x0 + i * step, corner[i, j], low[2] + j * step), (x0 + (i + 1) * step, corner[i + 1, j], low[2] + j * step), (x0 + (i + 1) * step, corner[i + 1, j + 1], low[2] + (j + 1) * step),
             (x0 + i * step, corner[i, j + 1], low[2] + (j + 1) * step)] for i, j in zip(*np.nonzero(use))]


def wheel_sheet(points, hubs, level, low, high, ridge):
    """Seen from the side: where a straight line through a wheel house meets nothing on its way across the car, the sunlit road beyond shone beside the tyre. A sheet in the car's
    middle closes it. ridge: the height of the skin on the middle line, under which it ends: over it, it stood out of the McLaren's low bonnet as a fin."""
    nz, ny = len(level), int((high[1] - low[1]) / CELL)
    k, j = np.floor((points[:, 2] - low[2]) / CELL).astype(int), np.floor((points[:, 1] - low[1]) / CELL).astype(int)
    ok = (k >= 0) & (j >= 0) & (k < nz) & (j < ny)
    met = np.zeros((nz, ny), bool)
    met[k[ok], j[ok]] = True
    z, y = low[2] + (np.arange(nz) + 0.5) * CELL, low[1] + (np.arange(ny) + 0.5) * CELL
    house = np.zeros((nz, ny), bool)
    for hub in (hubs[:2].mean(0), hubs[2:].mean(0)):
        house |= (np.abs(z - hub[2]) < 0.52)[:, None] & (y < hub[1] + 0.40)[None, :]
    house &= (y[None, :] > level[:, None] - 0.01) & (y[None, :] < ridge[:, None] - 0.03)
    is_open = house & ~met
    sheet = grow(is_open, 3) & house
    quads = [[(0.0, low[1] + a * CELL, low[2] + i * CELL), (0.0, low[1] + b * CELL, low[2] + i * CELL), (0.0, low[1] + b * CELL, low[2] + (i + 1) * CELL), (0.0, low[1] + a * CELL, low[2] + (i + 1) * CELL)]
             for i, a, b in runs(sheet)] if is_open.sum() > 6 else []
    return quads, float(is_open.sum() / max(house.sum(), 1))


def find(triangles, hubs, eye):
    points = points_on(np.asarray(triangles, np.float64), 0.016)
    hubs = np.asarray(hubs)
    low, high = points.min(0), points.max(0)
    between = float(np.abs(hubs[:, 0]).min()) - 0.17          # inside of the tyres, turned ones too
    nx, nz, ny = int(2 * between / CELL), int((high[2] - low[2]) / CELL), int((high[1] - low[1]) / CELL)
    x0 = -nx * CELL / 2
    lowest = nearest(points, 0, 2, points[:, 1], (x0, low[2]), (nx, nz))
    top = -nearest(points, 0, 2, -points[:, 1], (x0, low[2]), (nx, nz))
    floor, level, floor_share = floor_sheet(lowest, top, x0, low[2])
    radiator, bay_share, maps = radiator_sheet(points[np.abs(points[:, 0]) < between + 0.1], top, level, x0, low, (nx, ny))
    lid = lid_sheet(points, low, high, hubs, eye, level)
    middle = top[nx // 2 - 2:nx // 2 + 2]
    ridge = np.where(np.isfinite(middle).any(axis=0), np.where(np.isfinite(middle), middle, np.inf).min(axis=0), -np.inf)
    wheels, side_share = wheel_sheet(points, hubs, level, low, high, ridge)
    quads = {name: np.array(q, np.float64).reshape(-1, 4, 3) for name, q in (("floor", floor), ("radiator", radiator), ("lid", lid), ("wheels", wheels))}
    return quads, {"floor": floor_share, "radiator": bay_share, "wheels": side_share}, maps


def mesh(quads):
    """The sheets as one mesh drawn from both sides: positions, normals and triangles."""
    q = np.concatenate(list(quads.values()))
    if not len(q):
        return None
    n = np.cross(q[:, 1] - q[:, 0], q[:, 3] - q[:, 0])
    n /= np.maximum(np.linalg.norm(n, axis=1), 1e-12)[:, None]
    k = np.arange(len(q) * 4).reshape(-1, 4)
    one = np.concatenate([k[:, [0, 1, 2]], k[:, [0, 2, 3]]])
    return np.concatenate([q.reshape(-1, 3)] * 2), np.concatenate([np.repeat(n, 4, 0), -np.repeat(n, 4, 0)]), np.concatenate([one, one[:, ::-1] + len(q) * 4])
