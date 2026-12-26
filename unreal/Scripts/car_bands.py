"""The black edge of a car's windows (0.93), for prepare_model_car.py: the band printed on the glass, or on the older cars the rubber round it.

Most of the models end their glass at the paint, and from behind, where every chase picture looks, the rear window was a hole cut into coloured card. Here a window gets a ring along the edge
that one sees: where the paint, a frame or the glass's own end stops the light. A print lies half a millimetre under the glass, as in life, and mirrors nothing itself: the pane over it does, so what
the pane mirrors runs on over the band without a step (over the glass, with a mirror of its own, it stood there two to six times as bright as the pane, and in blotches: the steps of its normals in the
picture's buffers). Where it laps over the paint it lies over that; a rubber lies over the glass, and so does the 458's rear print, with a mirror of its own (on_top). From the seat it is black too. It goes
into the glass's mesh: what breaks the pane takes its print along (crash_prepare.py).

rings(key, ...) makes them after BANDS; needs scipy, which Blender's Python has not: prepare_model_car.py loads this module in main()."""
import math

import numpy as np
from scipy import ndimage as ndi
from scipy.spatial import cKDTree

CELL = 0.002          # metres: the maps in which a window is measured
LIFT = 0.0005         # the ring over the glass, a print under it
STEP = 0.012          # between two corners along the ring
EVEN = 0.022          # the inner edge evened along its way: a printed edge has no kinks, and its corners are round
OVERHANG = 0.030      # what stands farther than this over the glass (a spoiler) does not end the window
ARMS = 0.026          # half the width of what may lie across a window without ending it: a wiper

# The windows that lack it, by the end or side they look to. wide: the band's width; sides: its width at the two upright sides, where that is another; rubber: a seal (dull, rounded) in place of a
# print; lap: how far it lies out over the paint, where glass and paint cut through each other at a flat angle and their line is a saw; bar: how long the upper edge runs straight at least (under a
# spoiler, whose hollows would end the window higher in its middle); on_top: the print lies over the glass and mirrors by itself: under the 458's rear pane it showed the pane's own mirror of the plates
# beside it, black and in teeth, which the print's rougher one keeps soft.
BANDS = {
    "hothatch": {"rear": dict(wide=0.026, rubber=True), "front": dict(wide=0.018, rubber=True), "side": dict(wide=0.012, rubber=True)},
    "brz": {"rear": dict(wide=0.028, lap=0.008), "front": dict(wide=0.022)},
    "turbohatch": {"rear": dict(wide=0.030, lap=0.008, bar=0.44), "front": dict(wide=0.022, sides=0.011)},
    "458": {"rear": dict(wide=0.028, sides=0.060, on_top=True), "front": dict(wide=0.025)},
    "v8": {"front": dict(wide=0.025)},
}
LOOKS = {"print": ((0.0045, 0.0045, 0.0048), 0.07), "top": ((0.0045, 0.0045, 0.0048), 0.07), "rubber": ((0.0140, 0.0138, 0.0135), 0.52)}      # colour (linear), roughness


def looks_to(middle, way):
    """Which window a pane is."""
    if abs(way[0]) > 0.6:
        return "side"
    return "front" if way[2] < 0 else "rear"


class Map:
    """A pane seen along its own direction: the height of its glass and of what lies about it, on a grid."""

    def __init__(self, corners, way, solid):
        a = np.cross((0.0, 1.0, 0.0), way)
        a /= np.linalg.norm(a)
        self.m = np.stack([a, np.cross(way, a), way])
        q = corners @ self.m.T
        self.low = q[..., :2].reshape(-1, 2).min(0) - 0.05
        self.shape = tuple(np.ceil((q[..., :2].reshape(-1, 2).max(0) + 0.05 - self.low) / CELL).astype(int)[::-1])
        self.glass = self.heights(q)
        near = tuple(ndi.distance_transform_edt(~np.isfinite(self.glass), return_distances=False, return_indices=True))
        self.level = self.glass[near]                                  # carried on past its edge
        s = solid @ self.m.T
        x, y = (np.clip(((s[..., k].mean(1) - self.low[k]) / CELL).astype(int), 0, n - 1) for k, n in ((0, self.shape[1]), (1, self.shape[0])))
        inside = (s[..., 0].max(1) > self.low[0]) & (s[..., 0].min(1) < self.low[0] + CELL * self.shape[1]) & (s[..., 1].max(1) > self.low[1]) & (s[..., 1].min(1) < self.low[1] + CELL * self.shape[0])
        level = self.level[y, x]
        self.solid = self.heights(s[inside & (s[..., 2].max(1) > level - 0.012) & (s[..., 2].min(1) < level + OVERHANG)])

    def heights(self, q):
        """The uppermost height of the triangles over every cell, -inf where there is none."""
        h, w = self.shape
        best = np.full((h, w), -np.inf)
        u = (q[..., 0] - self.low[0]) / CELL - 0.5
        v = (q[..., 1] - self.low[1]) / CELL - 0.5
        area = (u[:, 1] - u[:, 0]) * (v[:, 2] - v[:, 0]) - (u[:, 2] - u[:, 0]) * (v[:, 1] - v[:, 0])
        j0, j1 = np.clip(np.ceil(u.min(1)), 0, w).astype(int), np.clip(np.floor(u.max(1)) + 1, 0, w).astype(int)
        i0, i1 = np.clip(np.ceil(v.min(1)), 0, h).astype(int), np.clip(np.floor(v.max(1)) + 1, 0, h).astype(int)
        for k in np.flatnonzero((np.abs(area) > 1e-9) & (j1 > j0) & (i1 > i0)):
            y, x = np.mgrid[i0[k]:i1[k], j0[k]:j1[k]]
            b = ((x - u[k, 0]) * (v[k, 2] - v[k, 0]) - (u[k, 2] - u[k, 0]) * (y - v[k, 0])) / area[k]
            c = ((u[k, 1] - u[k, 0]) * (y - v[k, 0]) - (x - u[k, 0]) * (v[k, 1] - v[k, 0])) / area[k]
            here = (b >= -1e-6) & (c >= -1e-6) & (b + c <= 1 + 1e-6)
            z = np.where(here, q[k, 0, 2] + b * (q[k, 1, 2] - q[k, 0, 2]) + c * (q[k, 2, 2] - q[k, 0, 2]), -np.inf)
            cut = best[i0[k]:i1[k], j0[k]:j1[k]]
            np.maximum(cut, z, out=cut)
        return best

    def at(self, field, p, order=1):
        return ndi.map_coordinates(field, [(p[:, 1] - self.low[1]) / CELL - 0.5, (p[:, 0] - self.low[0]) / CELL - 0.5], order=order, mode="nearest")

    def seen(self, bar=0.0):
        """How far each place lies inside the window's visible edge (metres, less than nothing outside), wipers left out."""
        there = np.isfinite(self.glass)
        light = there & ~(self.solid > self.glass)
        r = round(ARMS / CELL)
        closed = np.pad(light, r + 1)
        closed = ndi.distance_transform_edt(~closed) <= r
        closed = (ndi.distance_transform_edt(closed) > r)[r + 1:-r - 1, r + 1:-r - 1] & there
        label, count = ndi.label(ndi.binary_opening(closed, iterations=3))
        if not count:
            return None
        whole = ndi.binary_fill_holes(label == np.argmax(np.bincount(label.ravel())[1:]) + 1)
        if bar:
            whole = ndi.binary_opening(whole, np.ones((1, round(bar / CELL) | 1)))
        return ndi.gaussian_filter((ndi.distance_transform_edt(whole) - ndi.distance_transform_edt(~whole)) * CELL, 2.0)


def outline(m, inside, even):
    """The visible edge as a closed line of points STEP apart, anticlockwise as seen from outside: met by rays from the window's middle, then evened along its way."""
    i, j = np.nonzero(inside > 0)
    middle = m.low + (np.array((j.mean(), i.mean())) + 0.5) * CELL
    turn = np.linspace(0, 2 * math.pi, 1440, endpoint=False)
    way = np.stack([np.cos(turn), np.sin(turn)], 1)
    r = np.arange(0.0, 1.6, CELL / 2)
    field = np.stack([m.at(inside, middle + way * d) for d in r], 1)
    out = np.argmax(field <= 0, axis=1)
    k = np.arange(len(way))
    f0, f1 = field[k, out - 1], field[k, out]
    line = middle + way * (r[out - 1] + (r[1] - r[0]) * f0 / np.maximum(f0 - f1, 1e-9))[:, None]
    for spacing, sigma in ((0.002, even), (STEP, 0.0)):
        ends = np.r_[line, line[:1]]
        along = np.r_[0, np.cumsum(np.linalg.norm(np.diff(ends, axis=0), axis=1))]
        t = np.linspace(0, along[-1], max(24, round(along[-1] / spacing)), endpoint=False)
        line = np.stack([np.interp(t, along, ends[:, c]) for c in (0, 1)], 1)
        if sigma:
            line = ndi.gaussian_filter1d(line, sigma / spacing, axis=0, mode="wrap")
    return line


def ring(corners, way, at, solid, wide, sides=None, rubber=False, lap=0.0, bar=0.0, on_top=False, even=0.008):
    """The band of one pane: positions, normals, triangles; and how long its edge is. at: the pane's smooth surface (car_panes.surface)."""
    m = Map(corners, way, solid)
    inside = m.seen(bar)
    if inside is None:
        return None
    line = outline(m, inside, even)
    slope = np.gradient(inside, CELL)

    def inwards(p):
        g = np.stack([m.at(slope[1], p), m.at(slope[0], p)], 1)
        return g / np.maximum(np.linalg.norm(g, axis=1, keepdims=True), 1e-9)
    n = inwards(line)
    missing = lambda p: wide - m.at(inside, p)
    if sides:
        # Each stretch of the edge keeps its own width right into the corner, where the wide side and the narrow one meet square.
        dense = np.concatenate([line + (np.roll(line, -1, 0) - line) * f for f in np.linspace(0, 1, 6, endpoint=False)])
        upright = np.tile(np.abs(n[:, 0]) > 0.6, 6)
        side, rest = cKDTree(dense[upright]), cKDTree(dense[~upright])
        missing = lambda p: np.maximum(sides - side.query(p)[0], wide - rest.query(p)[0])
    # Inwards along the slope of the distance: at a corner narrower than the band the points run together on its bisector and never cross.
    inner = line.copy()
    for _ in range(80):
        left = missing(inner)
        if (left < 1e-4).all():
            break
        inner += inwards(inner) * np.clip(left, 0, CELL)[:, None]
    inner = ndi.gaussian_filter1d(inner, EVEN / STEP, axis=0, mode="wrap")
    # Outwards it ends under the paint where that stands over the glass (a centimetre under it if there is room: from the seat one looks in there), on the glass's own end where nothing does, or laps
    # over the paint.
    over = lambda p, d: m.at(np.where(np.isfinite(m.solid), m.solid, -9.0), p - n * d, 0) - m.at(m.level, p - n * d)
    covered = np.minimum(over(line, 0.003), over(line, 0.006)) > 0.0
    deep = np.min([over(line, d) for d in (0.003, 0.006, 0.009, 0.012)], axis=0) > 0.0008
    foot = np.where(covered, np.where(deep, 0.010, 0.004), 0.0)
    if lap:
        flat = np.maximum(over(line, 0.004), over(line, lap)) < 0.006
        reach = np.clip(ndi.gaussian_filter1d(ndi.binary_opening(np.r_[flat] & covered, iterations=2).astype(float), 3.0, mode="wrap") * 1.4 - 0.2, 0, 1)
        foot = foot * (1 - reach) + lap * reach
    outer = line - n * foot[:, None]
    rows = [outer, line, line + (inner - line) * 0.5, inner]
    count = len(line)
    i, j = np.meshgrid(np.arange(len(rows) - 1), np.arange(count), indexing="ij")
    a, b = (i * count + j).ravel(), (i * count + (j + 1) % count).ravel()
    t = np.concatenate([np.stack([a, b, b + count], 1), np.stack([a, b + count, a + count], 1)])
    ground = m.level
    if lap:
        # Over the paint too, as far as it stands no more than that over the glass.
        ground = np.where((m.solid > m.level) & (m.solid < m.level + 0.007), m.solid, m.level)
    flat = np.concatenate(rows)
    # Which corners lie under the glass: a print's, but for those of its outer edge that lie on the paint.
    under = np.zeros(len(flat), bool) if rubber or on_top else np.r_[(reach < 0.01) if lap else np.ones(count, bool), np.ones(count * (len(rows) - 1), bool)]
    high = m.at(ground, flat) + np.where(under, -LIFT, LIFT)
    # The panes are cut into flat faces: where one's edge stands between two corners of the ring it came through the black (or the black through it). The corners round it rise until none does; a print's
    # sink until no face of the glass lies under them.
    u, v = (q.ravel() for q in np.meshgrid(np.linspace(0, 1, 7), np.linspace(0, 1, 7)))
    w = np.stack([1 - u - v, u, v], 1)[u + v < 1.001]
    sunk = under[t].all(1)
    for _ in range(4):
        there = m.at(ground, np.einsum("sk,tkc->tsc", w, flat[t]).reshape(-1, 2)).reshape(len(t), -1) - high[t] @ w.T
        rise = np.zeros(len(flat))
        np.maximum.at(rise, t[~sunk].ravel(), np.repeat(np.clip((there + 0.6 * LIFT).max(1), 0, 0.004)[~sunk], 3))
        sink = np.zeros(len(flat))
        np.maximum.at(sink, t[sunk].ravel(), np.repeat(np.clip((0.6 * LIFT - there).max(1), 0, 0.004)[sunk], 3))
        high += np.where(under, -sink, rise)
    raised = np.repeat([0.0, 0.0010, 0.0014, 0.0] if rubber else np.zeros(len(rows)), count)
    points, normals = [], []
    for k, (q, z) in enumerate(zip(rows, np.split(high + raised, len(rows)))):
        p = np.c_[q, z] @ m.m
        points.append(p)
        slant = at(p)[1]
        if rubber:
            lean = (-0.75, -0.45, 0.0, 0.75)[k]                         # round: it looks outwards at its outer edge, into the window at its inner one
            slant = slant + (np.c_[n, np.zeros(len(n))] @ m.m) * lean
        normals.append(slant / np.linalg.norm(slant, axis=1, keepdims=True))
    p, q = np.concatenate(points), np.concatenate(normals)
    face = np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]])
    t = t[np.linalg.norm(face, axis=1) > 1e-10]
    if np.einsum("ij,j->i", np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]]), way).sum() < 0:
        t = t[:, ::-1]
    # Its back, for the eye in the car.
    p, q, t = np.concatenate([p, p]), np.concatenate([q, -q]), np.concatenate([t, t[:, ::-1] + len(p)])
    return p, q, t, float(np.linalg.norm(np.roll(line, -1, 0) - line, axis=1).sum())


def rings(key, panes, solid):
    """The bands of a car's windows: {look: (positions, normals, triangles)}, and a line on each. panes: [(corners, way, at)] (car_panes.sheets); solid: the body's opaque triangles."""
    made, said = {}, []
    for corners, way, at in panes:
        middle = corners.reshape(-1, 3).mean(0)
        kind = looks_to(middle, way)
        rule = BANDS.get(key, {}).get(kind)
        # Not the lamps' covers, which are glass of the same name.
        if rule is None or np.linalg.norm(np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]), axis=1).sum() / 2 < 0.12 or middle[1] < 0.15:
            continue
        found = ring(corners, way, at, solid, **rule)
        if found is None:
            continue
        p, n, t, long = found
        made.setdefault("rubber" if rule.get("rubber") else "top" if rule.get("on_top") else "print", []).append((p, n, t))
        said.append(f"{kind} window: {long:.2f} m of black edge, {1000 * rule['wide']:.0f} mm wide{', %.0f at its sides' % (1000 * rule['sides']) if 'sides' in rule else ''}, {len(t)} triangles")
    out = {}
    for look, parts in made.items():
        start = np.cumsum([0] + [len(p) for p, _, _ in parts])
        out[look] = np.concatenate([p for p, _, _ in parts]), np.concatenate([n for _, n, _ in parts]), np.concatenate([t + k for (_, _, t), k in zip(parts, start)])
    return out, said
