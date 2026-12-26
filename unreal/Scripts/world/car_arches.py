"""The inside of the wheel arches, for car_outside.py (0.94).

The BRZ's model has no wheel housings: between the tyre and the wing one saw through the car to the land behind it, 500 cm2 at each wheel from the side (measured by drawing the car's own triangles as seen from there).
Here each arch gets what a real one has, a half barrel round the tyre and the wall behind it, matt black.

It begins just behind the arch's own lip, which is found by looking at the flank from the side, and goes inwards; every point of it stays under the body's skin, which is found by cutting the body along planes across the
axle: a barrel of one radius would have come through the wing where that runs low over the tyre."""
import numpy as np
from scipy import ndimage as ndi

ROOM = 0.060          # between the tyre and the barrel
SKIN = 0.006          # under the body's own skin
CELL = 0.002
INWARDS = 0.16        # behind the tyre's inner face: the front wheels turn


def flank(q, z0=-0.50, z1=0.50, y0=-0.30, y1=0.55):
    """How far out the body stands, seen straight from the side: a grid over z and y round the hub (nan: nothing there)."""
    out = np.full((round((y1 - y0) / CELL), round((z1 - z0) / CELL)), -np.inf)
    p = np.stack([(q[..., 2] - z0) / CELL - 0.5, (q[..., 1] - y0) / CELL - 0.5], -1)
    e1, e2 = p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]
    area = e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0]
    for i in np.flatnonzero(np.abs(area) > 1e-3):
        c0, r0 = np.maximum(np.floor(p[i].min(0)).astype(int), 0)
        c1, r1 = np.minimum(np.ceil(p[i].max(0)).astype(int) + 1, (out.shape[1], out.shape[0]))
        if c1 <= c0 or r1 <= r0:
            continue
        x, y = np.meshgrid(np.arange(c0, c1) - p[i, 0, 0], np.arange(r0, r1) - p[i, 0, 1])
        u = (x * e2[i, 1] - y * e2[i, 0]) / area[i]
        v = (y * e1[i, 0] - x * e1[i, 1]) / area[i]
        inside = (u >= -1e-6) & (v >= -1e-6) & (u + v <= 1 + 1e-6)
        if inside.any():
            deep = q[i, 0, 0] + u * (q[i, 1, 0] - q[i, 0, 0]) + v * (q[i, 2, 0] - q[i, 0, 0])
            part = out[r0:r1, c0:c1]
            part[inside] = np.maximum(part[inside], deep[inside])
    return out


def over(q, x, way, beyond):
    """From the axle outwards in the plane x, along each direction: how far away the first skin stands past a radius (inf: none)."""
    d = q[..., 0] - x
    cut = q[(d.min(1) < 0) & (d.max(1) > 0)]
    if not len(cut):
        return np.full(len(way), np.inf)
    d = cut[..., 0] - x
    ends = []
    for a, b in ((0, 1), (1, 2), (2, 0)):
        t = d[:, a] / np.where(d[:, a] == d[:, b], np.inf, d[:, a] - d[:, b])
        ends.append(np.where((d[:, a] * d[:, b] < 0)[:, None], cut[:, a, 1:] + t[:, None] * (cut[:, b, 1:] - cut[:, a, 1:]), np.nan))
    ends = np.stack(ends, 1)                                           # y, z; two of the three are there
    order = np.argsort(np.isnan(ends[..., 0]), axis=1)[:, :2]
    a, b = (ends[np.arange(len(ends)), order[:, k]] for k in (0, 1))
    good = ~(np.isnan(a).any(1) | np.isnan(b).any(1))
    a, b = a[good][None], (b - a)[good][None]
    w = way[:, None]
    det = w[..., 0] * -b[..., 1] + w[..., 1] * b[..., 0]
    det = np.where(np.abs(det) < 1e-12, np.nan, det)
    r = (a[..., 0] * -b[..., 1] + a[..., 1] * b[..., 0]) / det
    s = (w[..., 0] * a[..., 1] - w[..., 1] * a[..., 0]) / det
    r = np.where((s >= 0) & (s <= 1) & (r > beyond), r, np.inf)
    return np.nanmin(np.where(np.isnan(r), np.inf, r), axis=1)


def build(car, radius, half):
    """[(corners, normals, triangles)], one for each wheel; radius and half: the tyre's radius and half its width."""
    own = np.array(["/Wheel" in path or material.startswith(("GLP_Glass", "GLP_Lens")) for path, material in car.names])
    body = car.tri[~own[car.node]]
    turn = np.radians(np.arange(-35.0, 215.1, 2.5))                    # 0: ahead, 90: up
    way = np.stack([np.sin(turn), -np.cos(turn)], -1)                  # y, z
    steps = np.arange(radius + 0.004, radius + 0.150, 0.001)
    out = []
    for w in range(4):
        hub = car.wheels[w]
        s = 1.0 if hub[0] > 0 else -1.0
        q = (body - hub) * (s, 1, 1)
        q = q[(q[..., 2].min(1) < 0.50) & (q[..., 2].max(1) > -0.50) & (q[..., 1].max(1) > -0.30) & (q[..., 1].min(1) < 0.55) & (q[..., 0].max(1) > -half - INWARDS - 0.05)]
        seen = flank(q)
        iy = np.clip(((way[:, None, 0] * steps + 0.30) / CELL).astype(int), 0, seen.shape[0] - 1)
        iz = np.clip(((way[:, None, 1] * steps + 0.50) / CELL).astype(int), 0, seen.shape[1] - 1)
        x = seen[iy, iz]
        skin = x > half - 0.060                                        # the wing's outside, not something deep in the arch
        has = skin.any(1)
        first = skin.argmax(1)
        lip, edge = steps[first], x[np.arange(len(turn)), first]
        name, count = ndi.label(has)
        if not count:
            continue
        keep = name == 1 + np.argmax(ndi.sum(has, name, range(1, count + 1)))
        lip, edge, d = ndi.median_filter(lip[keep], 3, mode="nearest"), ndi.minimum_filter1d(edge[keep], 3, mode="nearest"), way[keep]
        least, most = radius + 0.012, radius + ROOM
        rows = [(edge - 0.004, lip + 0.002)]
        for x_at, want in ((float(np.median(edge)) - 0.030, np.maximum(lip + 0.004, most)), (0.0, np.full(len(d), most)), (-half - INWARDS, np.full(len(d), most))):
            limit = over(q, x_at, d, radius + 0.003) - SKIN
            r = np.minimum(want, limit)
            r = np.minimum(ndi.gaussian_filter1d(ndi.minimum_filter1d(r, 5, mode="nearest"), 1.5, mode="nearest"), limit)
            rows.append((np.full(len(d), x_at), np.maximum(r, least)))
        rows.append((np.full(len(d), -half - INWARDS), np.full(len(d), 0.11)))
        p = np.stack([np.stack([a, r * d[:, 0], r * d[:, 1]], -1) for a, r in rows])
        n = np.repeat(np.stack([np.zeros(len(d)), -d[:, 0], -d[:, 1]], -1)[None], len(rows), 0)
        # the wall has corners of its own, so that the barrel does not shade into it
        p, n = np.concatenate([p[:4], p[3:4], p[4:]]), np.concatenate([n[:4], np.repeat(np.array([[[1.0, 0, 0]]]), len(d), 1), np.repeat(np.array([[[1.0, 0, 0]]]), len(d), 1)])
        m, k = p.shape[:2]
        a = np.arange(m * k).reshape(m, k)
        t = []
        for i in (0, 1, 2, 4):
            t += [np.stack([a[i, :-1], a[i, 1:], a[i + 1, 1:]], -1), np.stack([a[i, :-1], a[i + 1, 1:], a[i + 1, :-1]], -1)]
        t = np.concatenate(t)
        p, n = p.reshape(-1, 3), n.reshape(-1, 3)
        wrong = (np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]]) * n[t].sum(1)).sum(1) < 0
        t[wrong] = t[wrong][:, ::-1]
        out.append((p * (s, 1, 1) + hub, n * (s, 1, 1), t if s > 0 else t[:, ::-1]))
        print(f"  wheel {w}: a housing over {np.degrees(turn[keep][-1] - turn[keep][0]):.0f} degrees, {(rows[2][1].min() - radius) * 1000:.0f} to {(rows[2][1].max() - radius) * 1000:.0f} mm over the tyre")
    return out
