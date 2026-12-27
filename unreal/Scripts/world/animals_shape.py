"""How an animal's skin is made for animals_make.py: tubes with elliptic sections round curved axes, melted into one another in a field of distances, and the skin taken off the field.

Axes: metres, x to the nose, y up, z to the animal's right (glTF's, as every mesh of the world scripts). A tube is a row of stations: a point of its axis, the way its section's "up" points, how far the
section reaches up, down and to the sides there, and how square it is (2 an ellipse). What belongs together (a neck and the head on it) carries a group's name, by which the skin is painted and bent later.
"""
import math

import numba as nb
import numpy as np


def smooth(a, b, x):
    t = np.clip((np.asarray(x, float) - a) / (b - a), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def unit(v):
    v = np.asarray(v, float)
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)


def curve(knots, values, at):
    """A smooth line through values at knots that does not swing over (monotone between neighbours: Fritsch and Carlson's tangents); values (n,) or (n, k)."""
    x, y, q = np.asarray(knots, float), np.asarray(values, float), np.asarray(at, float)
    flat = y.ndim == 1
    y = y[:, None] if flat else y
    if len(x) == 2:
        t = np.clip((q - x[0]) / (x[1] - x[0]), 0, 1)[:, None]
        out = y[0] * (1 - t) + y[1] * t
        return out[:, 0] if flat else out
    h = np.diff(x)[:, None]
    d = np.diff(y, axis=0) / h
    m = np.zeros_like(y)
    w1, w2 = 2 * h[1:] + h[:-1], h[1:] + 2 * h[:-1]
    same = d[:-1] * d[1:] > 0
    with np.errstate(divide="ignore", invalid="ignore"):
        m[1:-1] = np.where(same, (w1 + w2) / (w1 / np.where(same, d[:-1], 1) + w2 / np.where(same, d[1:], 1)), 0)
    m[0], m[-1] = d[0], d[-1]
    i = np.clip(np.searchsorted(x, q, side="right") - 1, 0, len(x) - 2)
    t = np.clip((q - x[i]) / (x[i + 1] - x[i]), 0, 1)[:, None]
    hh = h[i]
    out = y[i] * (2 * t**3 - 3 * t**2 + 1) + m[i] * hh * (t**3 - 2 * t**2 + t) + y[i + 1] * (-2 * t**3 + 3 * t**2) + m[i + 1] * hh * (t**3 - t**2)
    return out[:, 0] if flat else out


def round_line(points, n):
    """n points along a rounded line through the given ones (centripetal Catmull and Rom), and where along the given ones each lies (0, 1, 2 ...)."""
    p = np.asarray(points, float)
    if len(p) == 2:
        t = np.linspace(0, 1, n)
        return p[0] * (1 - t[:, None]) + p[1] * t[:, None], t
    e = np.vstack([2 * p[0] - p[1], p, 2 * p[-1] - p[-2]])
    k = np.concatenate([[0], np.cumsum(np.maximum(np.linalg.norm(np.diff(e, axis=0), axis=1), 1e-6) ** 0.5)])
    at = np.linspace(0, len(p) - 1, n)
    out = np.empty((n, 3))
    for j, s in enumerate(at):
        i = min(int(s), len(p) - 2)
        k0, k1, k2, k3 = k[i:i + 4]
        t = k1 + (s - i) * (k2 - k1)
        a1 = (k1 - t) / (k1 - k0) * e[i] + (t - k0) / (k1 - k0) * e[i + 1]
        a2 = (k2 - t) / (k2 - k1) * e[i + 1] + (t - k1) / (k2 - k1) * e[i + 2]
        a3 = (k3 - t) / (k3 - k2) * e[i + 2] + (t - k2) / (k3 - k2) * e[i + 3]
        b1 = (k2 - t) / (k2 - k0) * a1 + (t - k0) / (k2 - k0) * a2
        b2 = (k3 - t) / (k3 - k1) * a2 + (t - k1) / (k3 - k1) * a3
        out[j] = (k2 - t) / (k2 - k1) * b1 + (t - k1) / (k2 - k1) * b2
    return out, at


class Tube:
    """points (n, 3); reach (n, 3): up, down, aside; up: one direction or one a station; melt: how wide it flows into what is there already; power: 2 an ellipse, more a rounded box; cap: how far the ends bulge, times
    the section; start: the number of its first station, where a limb is made of more than one tube."""

    def __init__(self, group, points, reach, up=(0.0, 1.0, 0.0), melt=0.03, power=2.0, cap=0.8, n=None, straight=False, start=0):
        self.group, self.melt, self.cap = group, melt, cap
        points, reach = np.asarray(points, float), np.asarray(reach, float)
        if reach.ndim == 1:
            reach = np.stack([reach, reach, reach], 1)
        elif reach.shape[1] == 2:
            reach = np.stack([reach[:, 0], reach[:, 0], reach[:, 1]], 1)
        up = np.asarray(up, float)
        up = np.repeat(up[None], len(points), 0) if up.ndim == 1 else up
        power = np.full(len(points), power, float) if np.ndim(power) == 0 else np.asarray(power, float)
        n = n or max(3, 5 * (len(points) - 1) + 1)
        if straight:
            at = np.linspace(0, len(points) - 1, n)
            self.c = np.stack([np.interp(at, np.arange(len(points)), points[:, k]) for k in range(3)], 1)
        else:
            self.c, at = round_line(points, n)
        knots = np.arange(len(points))
        self.at = at + start                                    # where along the given stations
        self.r = np.maximum(curve(knots, reach, at), 1e-4)
        self.e = curve(knots, power, at)
        t = np.gradient(self.c, axis=0)
        self.t = unit(t)
        u = np.stack([np.interp(at, knots, up[:, k]) for k in range(3)], 1)
        u -= (u * self.t).sum(1, keepdims=True) * self.t
        self.u = unit(u)
        self.s = np.cross(self.t, self.u)                       # aside: to the animal's right for an axis that runs to the nose with its up upwards

    def box(self, more):
        m = self.r.max(1, keepdims=True) + more
        return (self.c - m).min(0), (self.c + m).max(0)


@nb.njit(parallel=True, fastmath=True, cache=True)
def _field(p, c, u, s, t, r, e, cap, D, Q):
    """The distance of points to a tube (D) and where along its stations (Q, in segments) the nearest section lies."""
    n = len(c) - 1
    for i in nb.prange(len(p)):
        best, where = 1e9, 0.0
        for k in range(n):
            dx, dy, dz = c[k + 1, 0] - c[k, 0], c[k + 1, 1] - c[k, 1], c[k + 1, 2] - c[k, 2]
            ox, oy, oz = p[i, 0] - c[k, 0], p[i, 1] - c[k, 1], p[i, 2] - c[k, 2]
            l2 = dx * dx + dy * dy + dz * dz + 1e-12
            f = (ox * dx + oy * dy + oz * dz) / l2
            f = 0.0 if f < 0.0 else 1.0 if f > 1.0 else f
            ox -= f * dx; oy -= f * dy; oz -= f * dz
            rr = math.sqrt(ox * ox + oy * oy + oz * oz)
            g = 1.0 - f
            if rr - max(r[k, 0], r[k, 1], r[k, 2], r[k + 1, 0], r[k + 1, 1], r[k + 1, 2]) > best:
                continue
            a = ox * (u[k, 0] * g + u[k + 1, 0] * f) + oy * (u[k, 1] * g + u[k + 1, 1] * f) + oz * (u[k, 2] * g + u[k + 1, 2] * f)
            b = ox * (s[k, 0] * g + s[k + 1, 0] * f) + oy * (s[k, 1] * g + s[k + 1, 1] * f) + oz * (s[k, 2] * g + s[k + 1, 2] * f)
            w = ox * (t[k, 0] * g + t[k + 1, 0] * f) + oy * (t[k, 1] * g + t[k + 1, 1] * f) + oz * (t[k, 2] * g + t[k + 1, 2] * f)
            j = 0 if a >= 0 else 1
            ra = r[k, j] * g + r[k + 1, j] * f
            rb = r[k, 2] * g + r[k + 1, 2] * f
            q = e[k] * g + e[k + 1] * f
            h = (abs(a) / ra) ** q + (abs(b) / rb) ** q
            h = h ** (2.0 / q)
            rc = cap * min(ra, rb)
            if f == 0.0 or f == 1.0:                             # beyond a piece's end; between two pieces on the outside of a bend w is next to nothing
                h += (w / rc) ** 2
            h = math.sqrt(h)
            d = rr * (1.0 - 1.0 / h) if h > 1e-6 else -min(ra, rb)
            if h < 1.0:                                          # inside: never deeper than the thin way out
                d = max(d, -min(ra, rb) * (1.0 - h) - 1e-9) if h > 1e-6 else d
            if d < best:
                best, where = d, k + f
        D[i] = best
        Q[i] = where


def distance(tube, p):
    d, q = np.empty(len(p)), np.empty(len(p))
    _field(np.ascontiguousarray(p, float), tube.c, tube.u, tube.s, tube.t, tube.r, tube.e, tube.cap, d, q)
    return d, q


def melt(a, b, k):
    """Both together, with a fillet about k wide where they meet."""
    h = np.maximum(k - np.abs(a - b), 0.0) / k
    return np.minimum(a, b) - h * h * k * 0.25


def field(tubes, p):
    """The whole animal's distance at points."""
    out = np.full(len(p), 1e3)
    for t in tubes:
        lo, hi = t.box(t.melt + 0.05)
        on = np.flatnonzero(((p > lo) & (p < hi)).all(1))
        if len(on):
            d, _ = distance(t, p[on])
            out[on] = melt(out[on], d, t.melt)
    return out


def grid(tubes, cell):
    lo = np.min([t.box(0.0)[0] for t in tubes], 0) - 3 * cell
    hi = np.max([t.box(0.0)[1] for t in tubes], 0) + 3 * cell
    n = np.ceil((hi - lo) / cell).astype(int) + 1
    f = np.full(n, 1e3, np.float32)
    for t in tubes:
        a, b = t.box(t.melt + 3 * cell)
        i, j = np.clip(((a - lo) / cell).astype(int), 0, n - 1), np.clip(((b - lo) / cell).astype(int) + 2, 1, n)
        ax = [lo[k] + cell * np.arange(i[k], j[k]) for k in range(3)]
        p = np.stack(np.meshgrid(*ax, indexing="ij"), -1).reshape(-1, 3)
        d, _ = distance(t, p)
        part = f[i[0]:j[0], i[1]:j[1], i[2]:j[2]]
        f[i[0]:j[0], i[1]:j[1], i[2]:j[2]] = melt(part.astype(float), d.reshape(part.shape), t.melt)
    return f, lo


def skin(f, lo, cell):
    """The surface where the field is nought, one point a cell it runs through (surface nets), as triangles turned outwards."""
    inside = f < 0
    n = np.array(f.shape) - 1
    corners = [(a, b, c) for a in (0, 1) for b in (0, 1) for c in (0, 1)]
    count = np.zeros(n, np.int8)
    for a, b, c in corners:
        count += inside[a:n[0] + a, b:n[1] + b, c:n[2] + c]
    cells = np.argwhere((count > 0) & (count < 8))
    number = np.full(n, -1, np.int64)
    number[tuple(cells.T)] = np.arange(len(cells))
    total, times = np.zeros((len(cells), 3)), np.zeros(len(cells))
    value = {o: f[cells[:, 0] + o[0], cells[:, 1] + o[1], cells[:, 2] + o[2]].astype(float) for o in corners}
    for o in corners:
        for k in range(3):
            if o[k]:
                continue
            q = tuple(v + (i == k) for i, v in enumerate(o))
            a, b = value[o], value[q]
            cut = (a < 0) != (b < 0)
            s = np.where(cut, a / np.where(cut, a - b, 1.0), 0.0)
            at = np.array(o, float) + np.eye(3)[k] * s[:, None]
            total += at * cut[:, None]
            times += cut
    points = lo + cell * (cells + total / times[:, None])
    faces = []
    for k in range(3):
        u, v = (k + 1) % 3, (k + 2) % 3
        a = np.take(inside, range(f.shape[k] - 1), k)
        b = np.take(inside, range(1, f.shape[k]), k)
        edges = np.argwhere(a != b)
        edges = edges[(edges[:, u] > 0) & (edges[:, v] > 0) & (edges[:, u] < n[u]) & (edges[:, v] < n[v])]
        flip = a[tuple(edges.T)]
        eu, ev = np.eye(3, dtype=int)[u], np.eye(3, dtype=int)[v]
        q = np.stack([number[tuple((edges - eu * i - ev * j).T)] for i, j in ((0, 0), (1, 0), (1, 1), (0, 1))], 1)
        q = np.where(flip[:, None], q, q[:, ::-1])
        faces.append(q)
    q = np.concatenate(faces)
    # Each square cut along its shorter way across.
    short = np.linalg.norm(points[q[:, 0]] - points[q[:, 2]], axis=1) < np.linalg.norm(points[q[:, 1]] - points[q[:, 3]], axis=1)
    t = np.where(short[:, None], np.stack([q[:, 0], q[:, 1], q[:, 2], q[:, 0], q[:, 2], q[:, 3]], 1), np.stack([q[:, 0], q[:, 1], q[:, 3], q[:, 1], q[:, 2], q[:, 3]], 1)).reshape(-1, 3)
    return points, t


def outward(tubes, p, step=0.004):
    """The skin's outward direction at points, from the field."""
    g = np.stack([field(tubes, p + d * step) - field(tubes, p - d * step) for d in np.eye(3)], 1)
    return unit(g)


def settle(tubes, p, times=3):
    """Points moved onto the skin."""
    for _ in range(times):
        d = field(tubes, p)
        p = p - outward(tubes, p) * np.clip(d, -0.03, 0.03)[:, None]
    return p


def belongs(tubes, p, soft=0.02):
    """Each point's share in every tube (n, tubes), which add up to one, and where along the tube's stations it lies (n, tubes)."""
    d, q = np.full((len(p), len(tubes)), 9.0), np.zeros((len(p), len(tubes)))
    for i, t in enumerate(tubes):
        lo, hi = t.box(0.35)
        on = np.flatnonzero(((p > lo) & (p < hi)).all(1))
        if len(on):
            d[on, i], q[on, i] = distance(t, p[on])
            q[on, i] = np.interp(q[on, i], np.arange(len(t.at)), t.at)
    w = np.exp(-(d - d.min(1, keepdims=True)) / soft)
    return w / w.sum(1, keepdims=True), q


def tidy(p, t, times=12):
    """The skin without its small ripples: points drawn to the middle of their neighbours and back again (Taubin), so nothing shrinks."""
    e = np.concatenate([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]])
    a, b = np.r_[e[:, 0], e[:, 1]], np.r_[e[:, 1], e[:, 0]]
    n = np.bincount(a, minlength=len(p))[:, None]
    for i in range(2 * times):
        m = np.stack([np.bincount(a, p[b, k], len(p)) for k in range(p.shape[1])], 1) / n
        p = p + (m - p) * (0.5 if i % 2 == 0 else -0.53)
    return p


def eased(v, t, times, count):
    """Values at the skin's points drawn smooth along it."""
    e = np.concatenate([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]])
    a, b = np.r_[e[:, 0], e[:, 1]], np.r_[e[:, 1], e[:, 0]]
    n = np.bincount(a, minlength=count)[:, None]
    for _ in range(times):
        v = 0.5 * v + 0.5 * np.stack([np.bincount(a, v[b, k], count) for k in range(v.shape[1])], 1) / n
    return v


def normals(p, t):
    """The skin's directions, faces weighed by their size."""
    n = np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]])
    o = np.stack([sum(np.bincount(t[:, k], n[:, c], len(p)) for k in range(3)) for c in range(3)], 1)
    return unit(o)


def leaf(root, along, out, length, wide, cup=0.35, thick=0.006, n=9, m=5):
    """An ear: a leaf from its root along a direction, hollow towards out, closed all round. Its points and triangles."""
    along, out = unit(along), np.asarray(out, float)
    out = unit(out - along * (out @ along))
    side = np.cross(along, out)
    s = np.linspace(0, 1, n)
    w = wide * np.interp(s, (0, 0.12, 0.42, 0.72, 0.92, 1), (0.42, 0.72, 1.0, 0.78, 0.33, 0.06))
    v = np.linspace(-1, 1, m)
    front, back = [], []
    for i in range(n):
        c = np.asarray(root, float) + along * length * s[i] - out * 0.10 * length * s[i] ** 2
        for j in range(m):
            q = c + side * w[i] * v[j] * (1 - 0.18 * cup) + out * cup * w[i] * v[j] ** 2
            h = thick * (1.6 - s[i]) * (1 - 0.7 * v[j] ** 2)
            front.append(q + out * h * 0.4)
            back.append(q - out * h)
    p = np.array(front + back)
    f = []
    q = lambda a, b, c, d: f.extend([(a, b, c), (a, c, d)])
    for i in range(n - 1):
        for j in range(m - 1):
            a, b, c, d = i * m + j, i * m + j + 1, (i + 1) * m + j + 1, (i + 1) * m + j
            q(a, b, c, d)
            k = n * m
            q(k + d, k + c, k + b, k + a)
        for j, turn in ((0, 1), (m - 1, 0)):
            a, d, k = i * m + j, (i + 1) * m + j, n * m
            q(*((a, d, k + d, k + a) if turn else (d, a, k + a, k + d)))
    for i, turn in ((0, 0), (n - 1, 1)):
        for j in range(m - 1):
            a, b, k = i * m + j, i * m + j + 1, n * m
            q(*((a, b, k + b, k + a) if turn else (b, a, k + a, k + b)))
    return p, outwards(p, np.array(f), np.asarray(root) + along * length * 0.4 + out * cup * wide * 0.2)


def outwards(p, t, inside=None):
    """Triangles turned so that the body they close has a positive volume."""
    a, b, c = p[t[:, 0]], p[t[:, 1]], p[t[:, 2]]
    o = p.mean(0) if inside is None else inside
    return t if np.einsum("ij,ij->i", a - o, np.cross(b - o, c - o)).sum() > 0 else t[:, ::-1]


def horn(points, radii, sides=7, n=None, flat=1.0, up=(0, 1, 0), tip=0.8):
    """A closed round rod along a rounded line: horns, antlers' beams and tines. flat: how much narrower across up."""
    n = n or 4 * (len(points) - 1) + 1
    c, at = round_line(points, n)
    r = curve(np.arange(len(points)), np.asarray(radii, float), at)
    t = unit(np.gradient(c, axis=0))
    u = np.repeat(np.asarray(up, float)[None], n, 0)
    u = unit(u - (u * t).sum(1, keepdims=True) * t)
    s = np.cross(t, u)
    a = 2 * np.pi * np.arange(sides) / sides
    ring = c[:, None] + r[:, None, None] * (np.cos(a)[None, :, None] * u[:, None] + flat * np.sin(a)[None, :, None] * s[:, None])
    p = np.vstack([ring.reshape(-1, 3), c[0] - t[0] * r[0] * 0.3, c[-1] + t[-1] * r[-1] * tip])
    f = []
    for i in range(n - 1):
        for j in range(sides):
            a, b = i * sides + j, i * sides + (j + 1) % sides
            f += [(a, b, b + sides), (a, b + sides, a + sides)]
    e = n * sides
    for j in range(sides):
        f += [(e, (j + 1) % sides, j), (e + 1, (n - 1) * sides + j, (n - 1) * sides + (j + 1) % sides)]
    return p, outwards(p, np.array(f))
