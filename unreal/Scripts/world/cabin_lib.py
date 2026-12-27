"""The vocabulary the cars' cabins are built with (0.90), for Blender 4.5 in the background: blender --background --factory-startup --python cabin_<key>.py

A maker's script:  sys.path.insert(0, <this folder>); from cabin_lib import *; car = start("flat12"); ...; car.finish()
The guide with a worked example is C:/temp/log/grudgelap/v90/cabin/LIBRARY.md.

Axes and units: metres. The car's frame is Blender's: x right, y forward, z up, from the car's centre of gravity. Things that sit on a face (a vent, a button, a dial, a needle, the
steering wheel, the mirror) are built in FACE coordinates: x right, y up, z out of the face towards the driver; a FRAME (4 x 4: right, up, out, origin) puts them into the car.
A SURFACE is a skin with coordinates (u, v) in metres on it, seen from its front u to the right and v up; panels are cut out of it, fittings and stitches are laid on it.
Everything returns new Geo (points, triangles, texture coordinates in metres, a material name per triangle); nothing is changed in place. Geo add with +.

Order in this file: frames and curves; Geo; surfaces and lifts; panels; sweeps and lathes; fields (solids that melt into each other); print; stitches; fittings; dials; steering wheel;
the car (start, materials, nodes, occlusion, dust, checks, export)."""
import copy
import json
import math
import os
import shutil
import struct
import subprocess
import sys
import time

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import barycentric_transform, delaunay_2d_cdt

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
UNREAL = os.path.dirname(os.path.dirname(HERE))
CABIN, PARTS = os.path.join(UNREAL, "Import", "Cabin"), os.path.join(UNREAL, "Import", "Cars", "parts")
MODELS = os.path.join(os.path.dirname(UNREAL), "game", "assets", "models")
WORK = "C:/temp/log/grudgelap/v90/cabin"
MM = 0.001


def log(*words):
    print("[cabin]", *words, flush=True)


# === frames and curves ================================================================================================================================================
def unit(v):
    """The vector (or each row) at length 1."""
    v = np.asarray(v, float)
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)


def frame(origin, out=(0, -1, 0), up=(0, 0, 1), spin=0.0):
    """A face's frame in the car: 4 x 4 with the columns right, up, out, origin. out points towards who looks at the face; spin turns it clockwise as they see it (degrees)."""
    out, up = unit(out), np.asarray(up, float)
    up = unit(up - out * (up @ out))
    right = np.cross(up, out)
    c, s = math.cos(math.radians(spin)), math.sin(math.radians(spin))
    m = np.eye(4)
    m[:3, 0], m[:3, 1], m[:3, 2], m[:3, 3] = c * right - s * up, s * right + c * up, out, origin
    return m


def shifted(f, x=0.0, y=0.0, z=0.0, spin=0.0, nod=0.0, yaw=0.0):
    """A frame moved by x, y, z in its own axes, then turned: spin clockwise about z, nod about x (the face looks up), yaw about y (the face looks to the right). Degrees."""
    c, s = np.cos(np.radians([spin, nod, yaw])), np.sin(np.radians([spin, nod, yaw]))
    a = np.array([[c[0], s[0], 0], [-s[0], c[0], 0], [0, 0, 1]])
    b = np.array([[1, 0, 0], [0, c[1], s[1]], [0, -s[1], c[1]]])
    d = np.array([[c[2], 0, s[2]], [0, 1, 0], [-s[2], 0, c[2]]])
    m = np.eye(4)
    m[:3, :3], m[:3, 3] = d @ b @ a, (x, y, z)
    return f @ m


def into(f, points):
    """Points of the car in a frame's own coordinates (a mirror's foot on the windscreen as the mirror sees it)."""
    return (np.asarray(points, float) - f[:3, 3]) @ f[:3, :3]


def jitter(f, seed, mm=0.3, degrees=0.25):
    """A frame a little out of line, as things are screwed in by hand."""
    r = np.random.default_rng(seed).uniform(-1, 1, 6)
    return shifted(f, *(r[:2] * mm * MM), r[2] * 0.3 * mm * MM, *(r[3:] * degrees))


def lengths(curve, closed=False):
    """Length along a polyline at each of its points (closed: one more, the whole)."""
    c = np.asarray(curve, float)
    c = np.vstack([c, c[:1]]) if closed else c
    return np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(c, axis=0), axis=1))]


def dense(curve, step, closed=False):
    """The polyline with no piece longer than step; its own points stay."""
    c = np.asarray(curve, float)
    ends = np.vstack([c, c[:1]]) if closed else c
    out = []
    for a, b in zip(ends[:-1], ends[1:]):
        n = max(1, math.ceil(np.linalg.norm(b - a) / step - 1e-6))
        out += [a + (b - a) * k / n for k in range(n)]
    return np.array(out if closed else out + [ends[-1]])


def evenly(curve, step, closed=False):
    """Points at equal distances of about step along the polyline (its corners are cut)."""
    c = np.asarray(curve, float)
    s = lengths(c, closed)
    n = max(2, round(s[-1] / step))
    at = np.linspace(0, s[-1], n + 1)[: n if closed else n + 1]
    ends = np.vstack([c, c[:1]]) if closed else c
    return np.stack([np.interp(at, s, ends[:, k]) for k in range(ends.shape[1])], 1)


def rounded(points, r, closed=True, arc=6):
    """A polyline (2D or 3D) with every corner replaced by a true arc of radius r (one number, or one a point), arc pieces each. A radius too big for its edges is cut to fit."""
    p = np.asarray(points, float)
    n = len(p)
    r = np.broadcast_to(np.asarray(r, float), (n,))
    out = []
    for i in range(n):
        if not closed and i in (0, n - 1):
            out.append(p[i][None])
            continue
        a, b, c = p[i - 1], p[i], p[(i + 1) % n]
        la, lc = np.linalg.norm(a - b), np.linalg.norm(c - b)
        da, dc = (a - b) / max(la, 1e-12), (c - b) / max(lc, 1e-12)
        turn = math.pi - math.acos(np.clip(da @ dc, -1, 1))
        if r[i] <= 0 or turn < 0.02:
            out.append(b[None])
            continue
        t = min(r[i] * math.tan(turn / 2), 0.499 * la, 0.499 * lc)
        w, s = math.cos(turn / 2), np.linspace(0, 1, arc + 1)[:, None]
        q = (1 - s) ** 2, 2 * s * (1 - s) * w, s ** 2
        out.append((q[0] * (b + da * t) + q[1] * b + q[2] * (b + dc * t)) / sum(q))
    out = np.vstack(out)
    keep = np.linalg.norm(out - np.roll(out, 1, 0), axis=1) > 1e-7
    keep[0] |= not closed
    return out[keep]


def spline(points, step, closed=False):
    """A smooth curve through the points (centripetal Catmull-Rom), its pieces about step long."""
    p = np.asarray(points, float)
    if len(p) < 3 and not closed:
        return dense(p, step)
    q = np.vstack([p[-1:], p, p[:2]]) if closed else np.vstack([2 * p[0] - p[1], p, 2 * p[-1] - p[-2]])
    out = []
    for i in range(1, len(q) - 2):
        a, b, c, d = q[i - 1], q[i], q[i + 1], q[i + 2]
        t = np.cumsum([0] + [max(np.linalg.norm(y - x), 1e-9) ** 0.5 for x, y in ((a, b), (b, c), (c, d))])
        s = np.linspace(t[1], t[2], max(2, math.ceil(np.linalg.norm(c - b) / step) + 1))[:-1, None]
        a1, a2, a3 = ((t[k + 1] - s) * x + (s - t[k]) * y for k, (x, y) in enumerate(((a, b), (b, c), (c, d))))
        a1, a2, a3 = a1 / (t[1] - t[0]), a2 / (t[2] - t[1]), a3 / (t[3] - t[2])
        b1, b2 = ((t[2] - s) * a1 + (s - t[0]) * a2) / (t[2] - t[0]), ((t[3] - s) * a2 + (s - t[1]) * a3) / (t[3] - t[1])
        out.append(((t[2] - s) * b1 + (s - t[1]) * b2) / (t[2] - t[1]))
    return np.vstack(out + ([] if closed else [q[-2][None]]))


def rect(x0, y0, x1, y1, r=0.0, arc=6):
    """A rectangle between two corners, its corners rounded; counter-clockwise."""
    p = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    return rounded(p, r, arc=arc) if r > 0 else np.array(p, float)


def box2(w, h, r=0.0, arc=6):
    """A rounded rectangle w x h round the origin."""
    return rect(-w / 2, -h / 2, w / 2, h / 2, r, arc)


def circle(r, n=48, x=0.0, y=0.0, start=0.0, end=360.0):
    """A circle's points, or an arc's (degrees counter-clockwise from x)."""
    whole = abs(end - start) >= 359.999
    a = np.radians(np.linspace(start, end, n, endpoint=not whole))
    return np.stack([x + r * np.cos(a), y + r * np.sin(a)], 1)


def stroke2(points, widths):
    """The outline of a tapered stroke along a 2D polyline (widths: one a point), with round ends: limbs of a badge's animal, a needle, a swoosh."""
    p, w = np.asarray(points, float), np.broadcast_to(np.asarray(widths, float), (len(points),)) / 2
    s = lengths(p)
    fine = np.linspace(0, s[-1], max(8, len(p) * 8))
    q = np.stack([np.interp(fine, s, p[:, k]) for k in (0, 1)], 1)
    for _ in range(3):   # rounds the bends
        q[1:-1] = 0.25 * q[:-2] + 0.5 * q[1:-1] + 0.25 * q[2:]
    r, t = np.interp(fine, s, w), unit(np.gradient(q, axis=0))
    n = np.stack([-t[:, 1], t[:, 0]], 1)
    a0, a1 = math.degrees(math.atan2(*n[0][::-1])), math.degrees(math.atan2(*-n[-1][::-1]))
    return np.vstack([q - n * r[:, None], circle(r[-1], 8, *q[-1], a1, a1 + 180)[1:-1], (q + n * r[:, None])[::-1], circle(r[0], 8, *q[0], a0, a0 + 180)[1:-1]])


def moved2(points, x=0.0, y=0.0, turn=0.0):
    """2D points turned clockwise (degrees), then moved."""
    c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
    p = np.asarray(points, float)
    return np.stack([x + c * p[:, 0] + s * p[:, 1], y - s * p[:, 0] + c * p[:, 1]], 1)


def area2(poly):
    """A closed outline's area in m2: positive when it runs counter-clockwise."""
    p, q = np.asarray(poly, float), np.roll(np.asarray(poly, float), -1, 0)
    return 0.5 * float((p[:, 0] * q[:, 1] - q[:, 0] * p[:, 1]).sum())


def outward(poly, limit=1.6):
    """At each point of a closed 2D outline: the direction to its right-hand side (outside, when it runs counter-clockwise), longer at corners so that offsets stay parallel."""
    p = np.asarray(poly, float)
    d = unit(np.roll(p, -1, 0) - p)
    n = np.stack([d[:, 1], -d[:, 0]], 1)
    m = n + np.roll(n, 1, 0)
    return m / np.maximum((m * m).sum(1, keepdims=True) / 2, 2.0 / limit ** 2)


def offset(poly, by):
    """A closed outline moved outwards by `by` (inwards when negative); it must have no corner sharper than `by`."""
    p = np.asarray(poly, float)
    return p + outward(p) * (by if area2(p) > 0 else -by)


def inside(points, poly):
    """Which 2D points lie in the outline."""
    p, q = np.asarray(points, float), np.asarray(poly, float)
    x0, y0 = q.T
    x1, y1 = np.roll(q, -1, 0).T
    out = np.zeros(len(p), bool)
    for s in range(0, len(p), 4000):
        x, y = p[s:s + 4000, 0, None], p[s:s + 4000, 1, None]
        with np.errstate(divide="ignore", invalid="ignore"):
            cross = ((y0 > y) != (y1 > y)) & (x < (x1 - x0) * (y - y0) / (y1 - y0) + x0)
        out[s:s + 4000] = cross.sum(1) % 2 == 1
    return out


def clip2(poly, point, toward):
    """What of a closed 2D outline lies on the side of the line through `point` that `toward` points to (cutting a panel in two; leave a gap by moving the point)."""
    o, n = np.asarray(poly, float), unit(toward)
    d = (o - np.asarray(point, float)) @ n
    out = []
    for i in range(len(o)):
        j = (i + 1) % len(o)
        if d[i] >= 0:
            out.append(o[i])
        if (d[i] >= 0) != (d[j] >= 0):
            out.append(o[i] + (o[j] - o[i]) * d[i] / (d[i] - d[j]))
    out = np.array(out)
    return out[np.linalg.norm(out - np.roll(out, 1, 0), axis=1) > 1e-6] if len(out) else out


def near(points, curve, closed=False):
    """Of each point: its distance to the polyline, how far along the polyline the nearest place is, and on which side (+1 left, -1 right)."""
    p, c = np.asarray(points, float), np.asarray(curve, float)
    a = c if closed else c[:-1]
    b = np.roll(c, -1, 0) if closed else c[1:]
    d, s = b - a, lengths(c, closed)[:-1]
    l2 = np.maximum((d * d).sum(1), 1e-18)
    dist, along, side = np.empty(len(p)), np.empty(len(p)), np.empty(len(p))
    for k in range(0, len(p), 4000):
        r = p[k:k + 4000, None] - a[None]
        t = np.clip((r * d).sum(2) / l2, 0, 1)
        gap = r - t[..., None] * d
        g = (gap * gap).sum(2)
        i = g.argmin(1)
        row = np.arange(len(i))
        dist[k:k + 4000], along[k:k + 4000] = np.sqrt(g[row, i]), s[i] + t[row, i] * np.sqrt(l2[i])
        side[k:k + 4000] = np.where(d[i, 0] * r[row, i, 1] - d[i, 1] * r[row, i, 0] >= 0, 1.0, -1.0)
    return dist, along, side


# === Geo ================================================================================================================================================================
class Geo:
    """A piece of mesh: P points (n, 3), T triangles (m, 3) counter-clockwise seen from outside, UV (n, 2) in metres, C colour (n, 3; it multiplies the material's), A (n, 2) how much of
    the dust and of the wear it takes (1 = as usual), M a material a triangle (an index into names). Points on a seam of the texture are simply there twice: normals are made across them."""
    __slots__ = ("P", "T", "UV", "C", "A", "M", "names")

    def __init__(self, P, T, UV=None, mat="C_Plastic", C=None, A=None, M=None, names=None):
        self.P, self.T = np.asarray(P, float).reshape(-1, 3), np.asarray(T, np.int64).reshape(-1, 3)
        n = len(self.P)
        self.UV = np.zeros((n, 2)) if UV is None else np.asarray(UV, float).reshape(-1, 2)
        self.C = np.ones((n, 3)) if C is None else np.asarray(C, float)
        self.A = np.ones((n, 2)) if A is None else np.asarray(A, float)
        self.M = np.zeros(len(self.T), np.int64) if M is None else np.asarray(M, np.int64)
        self.names = [mat] if names is None else list(names)

    def like(self, **new):
        g = Geo.__new__(Geo)
        for k in Geo.__slots__:
            setattr(g, k, new.get(k, getattr(self, k)))
        return g

    @staticmethod
    def join(pieces):
        """One Geo out of several."""
        pieces = [g for g in pieces if g is not None and len(g.T)]
        if not pieces:
            return Geo(np.zeros((0, 3)), np.zeros((0, 3), int))
        names, M, T, at = [], [], [], 0
        for g in pieces:
            to = []
            for n in g.names:
                if n not in names:
                    names.append(n)
                to.append(names.index(n))
            M.append(np.array(to, np.int64)[g.M])
            T.append(g.T + at)
            at += len(g.P)
        return Geo(np.vstack([g.P for g in pieces]), np.vstack(T), np.vstack([g.UV for g in pieces]), C=np.vstack([g.C for g in pieces]), A=np.vstack([g.A for g in pieces]), M=np.concatenate(M), names=names)

    def __add__(self, other):
        return Geo.join([self, other])

    def __radd__(self, other):   # sum([...])
        return self if other == 0 or other is None else Geo.join([other, self])

    def at(self, f):
        """Into the car (or another frame) by a 4 x 4 frame."""
        f = np.asarray(f, float)
        g = self.like(P=self.P @ f[:3, :3].T + f[:3, 3])
        return g.flip() if np.linalg.det(f[:3, :3]) < 0 else g

    def move(self, x=0.0, y=0.0, z=0.0):
        """Moved along its own axes (metres)."""
        return self.like(P=self.P + np.array([x, y, z], float))

    def turn(self, degrees, axis=(0, 0, 1), about=(0, 0, 0)):
        """Turned about an axis through `about`, counter-clockwise seen against the axis (a right-hand screw)."""
        k, a = unit(axis), math.radians(degrees)
        K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
        R = np.eye(3) + math.sin(a) * K + (1 - math.cos(a)) * K @ K
        return self.like(P=(self.P - about) @ R.T + about)

    def mirror(self, axis=0, about=0.0):
        """The mirrored piece (axis 0: left for right)."""
        P = self.P.copy()
        P[:, axis] = 2 * about - P[:, axis]
        return self.like(P=P).flip()

    def flip(self):
        """Faces the other way."""
        return self.like(T=self.T[:, ::-1].copy())

    def scale(self, x, y=None, z=None):
        """Scaled (one number, or one an axis); the texture's size follows the mean of them."""
        s = np.array([x, x if y is None else y, x if z is None else z], float)
        g = self.like(P=self.P * s, UV=self.UV * abs(np.prod(s)) ** (1 / 3))
        return g.flip() if np.prod(s) < 0 else g

    def map(self, f):
        """Its points put through a function of yours ((n, 3) -> (n, 3)): bending, dishing, tapering. split() it first when its triangles are big."""
        return self.like(P=np.asarray(f(self.P), float))

    def of(self, mat):
        """All of it in this material."""
        return self.like(M=np.zeros(len(self.T), np.int64), names=[mat])

    def tint(self, r, g=None, b=None):
        """Multiplies its colour (one number, or r, g, b, or an array a point)."""
        c = np.asarray(r, float) if np.ndim(r) else np.array([r, r if g is None else g, r if b is None else b], float)
        return self.like(C=self.C * (c[:, None] if c.ndim == 1 and len(c) == len(self.P) and len(c) != 3 else c))

    def aged(self, dust=1.0, wear=1.0):
        """How much dust it gathers and wear it shows (0 none, 1 usual, 2 twice)."""
        return self.like(A=np.broadcast_to(np.array([dust, wear], float), (len(self.P), 2)).copy())

    def worn(self, centre, radius=0.03, amount=1.5):
        """More wear round a place (where hands take hold): amount is added to the wear share there and dies out over the radius."""
        k = np.exp(-((self.P - np.asarray(centre, float)) ** 2).sum(1) / radius ** 2)
        return self.like(A=self.A + np.stack([0 * k, amount * k], 1), C=self.C * (1 + 0.10 * amount * k[:, None]))

    def shift_uv(self, u=0.0, v=0.0, turn=0.0):
        """Moves (and turns, degrees) the texture, so that two equal parts do not show the same grain."""
        return self.like(UV=moved2(self.UV, u, v, turn))

    def boxed(self, turn=0.0):
        """Texture coordinates in metres from the piece's own axes, side by side (for solids without better ones)."""
        fn = np.cross(self.P[self.T[:, 1]] - self.P[self.T[:, 0]], self.P[self.T[:, 2]] - self.P[self.T[:, 0]])
        vn = np.zeros((len(self.P), 3))
        for k in range(3):
            np.add.at(vn, self.T[:, k], fn)
        axis = np.abs(vn[self.T].sum(1)).argmax(1)
        key = self.T * 3 + axis[:, None]
        used, T = np.unique(key, return_inverse=True)
        v, a = used // 3, used % 3
        P, s = self.P[v], np.sign(vn[v][np.arange(len(v)), a])
        UV = np.where((a == 0)[:, None], np.stack([P[:, 1] * s, P[:, 2]], 1), np.where((a == 1)[:, None], np.stack([-P[:, 0] * s, P[:, 2]], 1), np.stack([P[:, 0], P[:, 1] * s], 1)))
        return Geo(P, T.reshape(-1, 3), moved2(UV, turn=turn), C=self.C[v], A=self.A[v], M=self.M, names=self.names)

    def split(self, size):
        """Triangles cut until no edge is longer than size (flat pieces stay flat): the occlusion and the wear are stored at the points. size: metres, or a function of an edge's middle ((n, 3) -> (n,))."""
        g = self
        for _ in range(12):
            P, T = g.P, g.T
            e = np.stack([np.linalg.norm(P[T[:, (k + 1) % 3]] - P[T[:, k]], axis=1) for k in range(3)], 1)
            long = e > (np.stack([size((P[T[:, (k + 1) % 3]] + P[T[:, k]]) / 2) for k in range(3)], 1) if callable(size) else size)
            if not long.any():
                break
            # An edge is cut in both its triangles: by its points' places, since points on a texture's seam are there twice (the cut lies in the middle of both).
            a, b = np.minimum(T, T[:, [1, 2, 0]]), np.maximum(T, T[:, [1, 2, 0]])
            code = a * len(P) + b
            cut, where = np.unique(code[long], return_inverse=True)
            mid = np.full(T.shape, -1, np.int64)
            mid[long] = where + len(P)
            i, j = cut // len(P), cut % len(P)
            half = lambda X: np.vstack([X, (X[i] + X[j]) / 2])
            new, m = [], []
            n = long.sum(1)
            for count in range(4):
                rows = np.flatnonzero(n == count)
                if not len(rows):
                    continue
                t, h = T[rows], mid[rows]
                if count == 0:
                    new.append(t)
                    m.append(g.M[rows])
                elif count == 3:
                    for q in ((t[:, 0], h[:, 0], h[:, 2]), (h[:, 0], t[:, 1], h[:, 1]), (h[:, 2], h[:, 1], t[:, 2]), (h[:, 0], h[:, 1], h[:, 2])):
                        new.append(np.stack(q, 1))
                        m.append(g.M[rows])
                else:
                    first = (long[rows].argmax(1) if count == 1 else (~long[rows]).argmax(1) + 1) % 3
                    r = np.arange(len(rows))
                    t0, t1, t2 = t[r, first], t[r, (first + 1) % 3], t[r, (first + 2) % 3]
                    h0, h1 = h[r, first], h[r, (first + 1) % 3]
                    pieces = ((t0, h0, t2), (h0, t1, t2)) if count == 1 else ((h0, t1, h1), (t0, h0, h1), (t0, h1, t2))
                    for q in pieces:
                        new.append(np.stack(q, 1))
                        m.append(g.M[rows])
            g = Geo(half(P), np.vstack(new), half(g.UV), C=half(g.C), A=half(g.A), M=np.concatenate(m), names=g.names)
        return g

    def sound(self):
        """Without triangles of no area and points of no use."""
        P, T = self.P, self.T
        a = np.linalg.norm(np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]), axis=1)
        ok = a > 1e-13
        used, T = np.unique(T[ok], return_inverse=True)
        return Geo(P[used], T.reshape(-1, 3), self.UV[used], C=self.C[used], A=self.A[used], M=self.M[ok], names=self.names)

    def normals(self, angle=42.0):
        """(points, corners' point numbers, normals): points split where faces meet at more than `angle`; elsewhere shaded round, big faces counting more, so that narrow rounded edges
        leave the flats flat."""
        P, T = self.P, self.T
        weld = _weld(P)[T]
        c = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])
        area = np.linalg.norm(c, axis=1)
        fn = c / np.maximum(area, 1e-18)[:, None]
        w = np.empty(T.shape)
        for k in range(3):
            a, b = unit(P[T[:, (k + 1) % 3]] - P[T[:, k]]), unit(P[T[:, (k + 2) % 3]] - P[T[:, k]])
            w[:, k] = np.arccos(np.clip((a * b).sum(1), -1, 1)) * area
        flat, w, face = weld.ravel(), w.ravel(), np.repeat(np.arange(len(T)), 3)
        order = np.argsort(flat, kind="stable")
        ids, first, count = np.unique(flat[order], return_index=True, return_counts=True)
        N, limit = np.empty((len(flat), 3)), math.cos(math.radians(angle))
        for k in np.unique(count):
            rows = first[count == k]
            for s in range(0, len(rows), 200000 // max(k, 1) + 1):
                corner = order[rows[s:s + 200000 // max(k, 1) + 1, None] + np.arange(k)]
                n, ww = fn[face[corner]], w[corner]
                close = np.einsum("vik,vjk->vij", n, n) > limit
                N[corner] = np.einsum("vij,vj,vjk->vik", close, ww, n)
        length = np.linalg.norm(N, axis=1)
        N = np.where(length[:, None] > 1e-20, N / np.maximum(length, 1e-20)[:, None], fn[face])
        q = np.round(N * 500).astype(np.int64) + 512
        code = T.ravel() * (1 << 30) + (q[:, 0] << 20) + (q[:, 1] << 10) + q[:, 2]
        _, pick, corner = np.unique(code, return_index=True, return_inverse=True)
        return T.ravel()[pick], corner.reshape(-1, 3), N[pick]


def _weld(P, grain=2e-6):
    """A number a place: points nearer than the grain share it."""
    q = np.round(P / grain).astype(np.int64)
    q -= q.min(0)
    code = (q[:, 0] << 42) ^ (q[:, 1] << 21) ^ q[:, 2]
    return np.unique(code, return_inverse=True)[1]


def strip(rows, closed=False, uv=None, mat="C_Plastic"):
    """A skin over rows of points: rows (k, n, 3); its front is where (from row to row) x (along a row) points. closed: the rows are rings. uv (k, n(+1 when closed), 2)."""
    R = np.asarray(rows, float)
    k, n = R.shape[:2]
    if closed:
        R = np.concatenate([R, R[:, :1]], 1)
        n += 1
    if uv is None:
        a, b = np.cumsum(np.r_[0, np.linalg.norm(np.diff(R, axis=0), axis=2).mean(1)]), np.cumsum(np.r_[0, np.linalg.norm(np.diff(R, axis=1), axis=2).mean(0)])
        uv = np.stack(np.meshgrid(b, a), -1)
    i = np.arange(k * n).reshape(k, n)
    a, b, c, d = i[:-1, :-1].ravel(), i[1:, :-1].ravel(), i[1:, 1:].ravel(), i[:-1, 1:].ravel()
    return Geo(R, np.vstack([np.stack([a, b, c], 1), np.stack([a, c, d], 1)]), np.asarray(uv).reshape(-1, 2), mat)


def triangulate(loops, points=None, lines=()):
    """2D: loops[0] the border, the others holes; points inside to use, lines (polylines) to keep as edges. Returns (xy, triangles counter-clockwise)."""
    verts, edges, at = [], [], 0
    for loop in loops:
        n = len(loop)
        verts.append(np.asarray(loop, float))
        edges += [(at + i, at + (i + 1) % n) for i in range(n)]
        at += n
    for line in lines:
        n = len(line)
        verts.append(np.asarray(line, float))
        edges += [(at + i, at + i + 1) for i in range(n - 1)]
        at += n
    if points is not None and len(points):
        verts.append(np.asarray(points, float))
    xy = np.vstack(verts)
    v, _, f, *_ = delaunay_2d_cdt([Vector(p) for p in xy.tolist()], edges, [], 0, 1e-7, False)
    v, f = np.array([tuple(p) for p in v]), np.array(f, np.int64).reshape(-1, 3)
    mid = v[f].mean(1)
    keep = inside(mid, loops[0])
    for hole in loops[1:]:
        low, high = np.min(hole, 0), np.max(hole, 0)
        near_ = np.flatnonzero(keep & (mid >= low).all(1) & (mid <= high).all(1))
        if len(near_):
            keep[near_[inside(mid[near_], hole)]] = False
    f = f[keep]
    a = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
    f = np.where((a < 0)[:, None], f[:, ::-1], f)
    return v, f[np.abs(a) > 1e-14]


def sheet2(outline, holes=(), mat="C_Plastic", z=0.0, uv=None):
    """A flat cut-out in face coordinates (no edges of its own). uv: a function of the 2D points, or None for metres."""
    xy, t = triangulate([outline, *holes])
    return Geo(np.c_[xy, np.full(len(xy), z)], t, xy if uv is None else uv(xy), mat)


# === surfaces and what lifts them =======================================================================================================================================
class Lift:
    """A height over a surface as a function of (u, v): f((n, 2)) -> (n,). lines: [(curve, closed, distances)] and rows: distances from a panel's border, where the mesh must be finer."""

    def __init__(self, f, lines=(), rows=()):
        self.f, self.lines, self.rows = f, list(lines), tuple(rows)

    def __call__(self, uv):
        return self.f(uv)


def _soft_distance(uv, o):
    """How far inside a closed outline points lie, smooth everywhere (no mitres where two sides are equally near): (the integral of ds / r^3 along the outline / 2) ^ -1/2, which is the
    true distance near a straight side."""
    a, d = o, np.roll(o, -1, 0) - o
    l = np.linalg.norm(d, axis=1)
    keep = l > 1e-9
    a, d, l = a[keep], d[keep] / l[keep][:, None], l[keep]
    total = np.zeros(len(uv))
    for k in range(0, len(uv), 20000):
        q = uv[k:k + 20000, None] - a[None]
        s0 = -(q * d[None]).sum(2)
        s1 = s0 + l[None]
        h2 = np.maximum((q[..., 0] * d[None, :, 1] - q[..., 1] * d[None, :, 0]) ** 2, 1e-13)
        total[k:k + 20000] = ((s1 / np.sqrt(h2 + s1 * s1) - s0 / np.sqrt(h2 + s0 * s0)) / h2).sum(1)
    return np.sqrt(2 / np.maximum(total, 1e-6))


def pad(outline, height=0.003, width=0.014):
    """Padding under leather: the panel within the outline swells to `height`, over `width` from its border; a width of half the panel makes a cushion."""
    o = np.asarray(outline, float)

    def f(uv):
        h, within = np.zeros(len(uv)), inside(uv, o)
        h[within] = height * (1 - np.exp(-2.6 * _soft_distance(uv[within], o) / width))
        return h
    return Lift(f, rows=[width * k for k in (0.12, 0.3, 0.6, 1.0, 1.6)])


def groove(curve, depth=0.0012, width=0.0018, closed=False):
    """A sewn seam or a pressed line: the skin falls in along the curve, sharp in the middle."""
    c = np.asarray(curve, float)
    return Lift(lambda uv: -depth * np.exp(-near(uv, c, closed)[0] / width), lines=[(c, closed, [width * k for k in (0.3, 0.8, 1.6, 3.0)])])


def ridge(curve, height=0.0015, width=0.002, closed=False):
    """A welt or a moulded rib along the curve, round on top."""
    c = np.asarray(curve, float)
    return Lift(lambda uv: height * np.sqrt(np.clip(1 - (near(uv, c, closed)[0] / width) ** 2, 0, 1)), lines=[(c, closed, [width * k for k in (0.4, 0.75, 0.93, 1.0, 1.15)])])


def wave(amplitude=0.00025, size=0.12, seed=0, period=None):
    """Nothing is flat: slow undulation of a few tenths of a millimetre. period: the surface's U when it is closed that way (else the wave has a step where its ends meet)."""
    rng = np.random.default_rng(seed)
    k = rng.normal(size=(7, 2)) * (2 * math.pi / size) * rng.uniform(0.5, 1.3, (7, 1)) * 0.7
    if period:
        k[:, 0] = np.round(k[:, 0] * period / (2 * math.pi)) * 2 * math.pi / period
    ph, a = rng.uniform(0, 2 * math.pi, 7), rng.uniform(0.5, 1, 7)
    return Lift(lambda uv: amplitude * (np.cos(uv @ k.T + ph) @ a) / a.sum() * 2)


def dent(u, v, radius, depth):
    """A soft hollow (depth > 0) or swelling (depth < 0) round a place."""
    return Lift(lambda uv: -depth * np.exp(-((uv - (u, v)) ** 2).sum(1) / radius ** 2))


def creases(lines, depth=0.0008, width=0.0035):
    """Folds in soft leather: short curves that run out at both ends."""
    cs = [np.asarray(c, float) for c in lines]

    def f(uv):
        h = np.zeros(len(uv))
        for c in cs:
            d, s, _ = near(uv, c)
            h -= depth * np.exp(-(d / width) ** 2) * np.sin(np.pi * np.clip(s / lengths(c)[-1], 0, 1)) ** 0.7
        return h
    return Lift(f, lines=[(c, False, [width * k for k in (0.5, 1.0, 1.8)]) for c in cs])


class Surface:
    """A smooth skin through a grid of points (nu, nv, 3), with coordinates in metres: u along the first index, v along the second; its front is where du x dv points, so seen from
    the front v runs up when u runs right. Lengths are the grid's mean ones. Outside its borders it goes on straight."""

    def __init__(self, grid, closed_u=False, closed_v=False, lifts=()):
        G = np.asarray(grid, float)
        G = np.concatenate([G, G[:1]], 0) if closed_u else G
        G = np.concatenate([G, G[:, :1]], 1) if closed_v else G
        self.closed, self.lifts = (closed_u, closed_v), list(lifts)
        self.ku = np.r_[0, np.cumsum(np.maximum(np.linalg.norm(np.diff(G, axis=0), axis=2).mean(1), 1e-7))]
        self.kv = np.r_[0, np.cumsum(np.maximum(np.linalg.norm(np.diff(G, axis=1), axis=2).mean(0), 1e-7))]
        gu = self._slopes(G, self.ku, closed_u)
        gv = self._slopes(G.swapaxes(0, 1), self.kv, closed_v).swapaxes(0, 1)
        self.K = [[G, gv], [gu, self._slopes(gv, self.ku, closed_u)]]
        self.U, self.V = float(self.ku[-1]), float(self.kv[-1])
        self._tree = None

    @staticmethod
    def _slopes(P, k, closed):
        h = np.diff(k)
        h_ = h.reshape(-1, *([1] * (P.ndim - 1)))
        d = np.diff(P, axis=0) / h_
        m = np.empty_like(P)
        m[1:-1] = (h_[1:] * d[:-1] + h_[:-1] * d[1:]) / (h_[1:] + h_[:-1])
        m[0], m[-1] = d[0], d[-1]
        if closed:
            m[0] = m[-1] = (h[0] * d[-1] + h[-1] * d[0]) / (h[0] + h[-1])
        return m

    def lifted(self, *lifts):
        """The same surface with more lifts (pad, groove, wave ...)."""
        s = object.__new__(type(self))
        s.__dict__.update(self.__dict__)
        s.lifts, s._tree = self.lifts + list(lifts), None
        return s

    def _raw(self, uv):
        """Points and both slopes, without lifts."""
        uv = np.atleast_2d(np.asarray(uv, float))
        out, W, dW, cell = [], [], [], []
        for a, (k, closed) in enumerate(((self.ku, self.closed[0]), (self.kv, self.closed[1]))):
            x = np.mod(uv[:, a], k[-1]) if closed else np.clip(uv[:, a], 0, k[-1])
            out.append(np.zeros(len(uv)) if closed else uv[:, a] - x)
            i = np.clip(np.searchsorted(k, x, "right") - 1, 0, len(k) - 2)
            h = k[i + 1] - k[i]
            s = (x - k[i]) / h
            W.append([2 * s ** 3 - 3 * s ** 2 + 1, 3 * s ** 2 - 2 * s ** 3, (s ** 3 - 2 * s ** 2 + s) * h, (s ** 3 - s ** 2) * h])
            dW.append([(6 * s ** 2 - 6 * s) / h, (6 * s - 6 * s ** 2) / h, 3 * s ** 2 - 4 * s + 1, 3 * s ** 2 - 2 * s])
            cell.append(i)
        P, Pu, Pv = np.zeros((len(uv), 3)), np.zeros((len(uv), 3)), np.zeros((len(uv), 3))
        for a in range(4):
            for b in range(4):
                k = self.K[a // 2][b // 2][cell[0] + a % 2, cell[1] + b % 2]
                P += (W[0][a] * W[1][b])[:, None] * k
                Pu += (dW[0][a] * W[1][b])[:, None] * k
                Pv += (W[0][a] * dW[1][b])[:, None] * k
        return P + out[0][:, None] * Pu + out[1][:, None] * Pv, Pu, Pv

    def normal(self, uv):
        """The skin's outward directions at (n, 2) coordinates, lifts included."""
        _, a, b = self._raw(uv)
        return unit(np.cross(a, b))

    def height(self, uv):
        """How high the lifts stand over the bare skin there."""
        uv = np.atleast_2d(np.asarray(uv, float))
        return sum((l(uv) for l in self.lifts), np.zeros(len(uv)))

    def at(self, uv, out=0.0, lifts=True):
        """Points of the skin at (n, 2) coordinates, `out` metres in front of it."""
        P, a, b = self._raw(uv)
        return P + unit(np.cross(a, b)) * (np.asarray(out) + (self.height(uv) if lifts else 0.0)).reshape(-1, 1)

    def frame(self, u, v, spin=0.0, out=0.0):
        """The face frame at a place: right along u, up along v, out of the skin."""
        P, a, b = self._raw([[u, v]])
        n = unit(np.cross(a[0], b[0]))
        return frame(P[0] + n * (out + float(self.height([[u, v]])[0])), n, b[0] - a[0] * (a[0] @ b[0]) / (a[0] @ a[0]), spin)

    def _bvh(self):
        if self._tree is None:
            G = self.K[0][0]
            nu, nv = G.shape[:2]
            i = np.arange(nu * nv).reshape(nu, nv)
            a, b, c, d = i[:-1, :-1].ravel(), i[1:, :-1].ravel(), i[1:, 1:].ravel(), i[:-1, 1:].ravel()
            t = np.vstack([np.stack([a, b, c], 1), np.stack([a, c, d], 1)])
            uv = np.stack(np.meshgrid(self.ku, self.kv, indexing="ij"), -1).reshape(-1, 2)
            self._tree = BVHTree.FromPolygons(G.reshape(-1, 3).tolist(), t.tolist()), G.reshape(-1, 3), t, uv
        return self._tree

    def _uv_of(self, point, index):
        _, P, t, uv = self._bvh()
        a, b, c = (Vector(P[k]) for k in t[index])
        q = barycentric_transform(point, a, b, c, *(Vector((*uv[k], 0)) for k in t[index]))
        return np.array(q[:2])

    def find(self, point):
        """(u, v) of the place nearest to a point of the car."""
        place, _, index, _ = self._bvh()[0].find_nearest(Vector(point))
        return self._uv_of(place, index)

    def hit(self, origin, toward):
        """(u, v) where the line from origin through the point `toward` meets the skin, or None. hit(car.eye, p): what the driver sees at p."""
        d = unit(np.asarray(toward, float) - origin)
        place, _, index, _ = self._bvh()[0].ray_cast(Vector(origin), Vector(d))
        return None if place is None else self._uv_of(place, index)

    def drop(self, points, direction=(0, 0, -1)):
        """(n, 2) coordinates of points thrown onto the skin along a direction (those that miss: the nearest place)."""
        out = []
        for p in np.asarray(points, float):
            for d in (unit(direction), -unit(direction)):
                place, _, index, _ = self._bvh()[0].ray_cast(Vector(p - d * 1e-4), Vector(d))
                if place is not None:
                    break
            out.append(self.find(p) if place is None else self._uv_of(place, index))
        return np.array(out)

    def whole(self, margin=0.0, r=0.0):
        """The outline of all of it, `margin` in from its borders."""
        return rect(margin, margin, self.U - margin, self.V - margin, r)

    def rows(self, axis, step=0.01, bend=11.0, low=0.0, high=None):
        """Coordinates along u (axis 0) or v (axis 1) from low to high: `step` apart on the flats, closer where the skin turns (at most about `bend` degrees between two)."""
        k, end, wide = (self.ku, self.U, self.V) if axis == 0 else (self.kv, self.V, self.U)
        high = end if high is None else high
        fine = np.unique(np.clip(np.concatenate([[low, high], k[(k > low) & (k < high)], np.arange(low, high, step / 3)]), low, high))
        fine = fine[np.r_[True, np.diff(fine) > 1e-6]]
        across = np.linspace(0.02, 0.98, 21) * wide
        a, b = np.meshgrid(fine, across, indexing="ij")
        bare = Surface.normal(self if not self.lifts else self._bare(), np.stack([a, b] if axis == 0 else [b, a], -1).reshape(-1, 2)).reshape(len(fine), len(across), 3)
        turn = np.degrees(np.arccos(np.clip((bare[1:] * bare[:-1]).sum(2), -1, 1))).max(1)
        cost = np.r_[0, np.cumsum(np.maximum(np.diff(fine) / step, turn / bend))]
        return np.interp(np.linspace(0, cost[-1], max(2, math.ceil(cost[-1] - 1e-6) + 1)), cost, fine)

    def _bare(self):
        """The same surface without its lifts."""
        s = copy.copy(self)
        s.lifts = []
        return s

    def sheet(self, step=0.01, mat="C_Plastic", u=None, v=None):
        """All of the skin as a mesh, squares of about step, narrower where it turns; u, v: rows of coordinates of your own."""
        u = self.rows(0, step) if u is None else np.asarray(u, float)
        v = self.rows(1, step) if v is None else np.asarray(v, float)
        uv = np.stack(np.meshgrid(u, v, indexing="ij"), -1)
        return strip(self.at(uv.reshape(-1, 2)).reshape(len(u), len(v), 3), uv=uv, mat=mat)


class Plane(Surface):
    """A flat surface: the frame's x is u, its y is v (metres from its origin, both ways)."""

    def __init__(self, f, lifts=()):
        self.f, self.lifts, self._tree = np.asarray(f, float), list(lifts), None

    def _raw(self, uv):
        uv = np.atleast_2d(np.asarray(uv, float))
        f, one = self.f, np.ones((len(uv), 1))
        return f[:3, 3] + uv[:, :1] * f[:3, 0] + uv[:, 1:] * f[:3, 1], one * f[:3, 0], one * f[:3, 1]

    def find(self, point):
        return ((np.asarray(point, float) - self.f[:3, 3]) @ self.f[:3, :2])

    def hit(self, origin, toward):
        o, d = np.asarray(origin, float), np.asarray(toward, float) - origin
        t = ((self.f[:3, 3] - o) @ self.f[:3, 2]) / (d @ self.f[:3, 2])
        return self.find(o + d * t) if t > 0 else None

    def drop(self, points, direction=None):
        return np.array([self.find(p) for p in points])


FLAT = Plane(np.eye(4))


ABOVE = (0.0, -1.5, 2.0)   # a place high behind the seats: every front of a dashboard, a console and a door looks towards it


def loft(cage, radii=0.004, step=0.008, toward=None, arc=6, smooth=True, closed=False):
    """A Surface over a cage: cage[k][m] = the m-th corner of the k-th cross-section (3D), sections with equally many corners; between the sections the corners run smoothly (smooth) or
    straight, and every corner is a true arc of its radius (radii: one number, one a corner, or one a section and corner). u runs from section to section, v along them; closed: the last
    section runs on into the first (a hood's lip, a rim). toward: a point outside, on the front's side (ABOVE for a dashboard or a hood; the skin's place nearest to it shall face it): v is turned round when needed."""
    c = np.asarray(cage, float)
    K, m = c.shape[:2]
    r = np.broadcast_to(np.asarray(radii, float) if np.ndim(radii) != 1 else np.asarray(radii, float)[None], (K, m)).astype(float)
    if closed:
        c, r, K = np.concatenate([c, c[:1]]), np.concatenate([r, r[:1]]), K + 1
    knots = np.r_[0, np.cumsum(np.linalg.norm(np.diff(c, axis=0), axis=2).max(1))]
    full = np.concatenate([c, r[..., None]], -1)
    if smooth and K > 2:
        s = Surface._slopes(full, knots, closed)
        rows = []
        for i in range(K - 1):
            h = knots[i + 1] - knots[i]
            t = np.linspace(0, 1, max(2, math.ceil(h / step) + 1))[: None if i == K - 2 else -1, None, None]
            rows.append((2 * t ** 3 - 3 * t ** 2 + 1) * full[i] + (3 * t ** 2 - 2 * t ** 3) * full[i + 1] + (t ** 3 - 2 * t ** 2 + t) * h * s[i] + (t ** 3 - t ** 2) * h * s[i + 1])
        full = np.concatenate(rows)
    else:
        rows = [full[i] + (full[i + 1] - full[i]) * np.linspace(0, 1, max(2, math.ceil((knots[i + 1] - knots[i]) / step) + 1))[: None if i == K - 2 else -1, None, None] for i in range(K - 1)]
        full = np.concatenate(rows)
    P, R = full[..., :3], np.maximum(full[..., 3], 0.0004)
    out, last = [], P[:, 0]
    for j in range(1, m):
        if j < m - 1:
            a, b, d = P[:, j - 1], P[:, j], P[:, j + 1]
            la, ld = np.linalg.norm(a - b, axis=1), np.linalg.norm(d - b, axis=1)
            da, dd = unit(a - b), unit(d - b)
            turn = np.pi - np.arccos(np.clip((da * dd).sum(1), -1, 1))
            t = np.minimum(np.maximum(R[:, j] * np.tan(np.minimum(turn, 3.0) / 2), 0.0006), 0.49 * np.minimum(la, ld))[:, None]
            w = np.cos(turn / 2)[:, None]
            s = np.linspace(0, 1, arc + 1)
            bend = [((1 - x) ** 2 * (b + da * t) + 2 * x * (1 - x) * w * b + x ** 2 * (b + dd * t)) / ((1 - x) ** 2 + 2 * x * (1 - x) * w + x ** 2) for x in s]
        else:
            bend = [P[:, j]]
        n = max(1, math.ceil(np.linalg.norm(bend[0] - last, axis=1).max() / step))
        out += [last + (bend[0] - last) * k / n for k in range(n)]
        out += bend[:-1]
        last = bend[-1]
    G = np.stack(out + [last], 1)
    G = G[:-1] if closed else G
    s = Surface(G, closed)
    if toward is not None:
        uv = np.stack(np.meshgrid(np.linspace(0.02, 0.98, 60) * s.U, np.linspace(0.02, 0.98, 60) * s.V), -1).reshape(-1, 2)
        way = np.asarray(toward, float) - s.at(uv)
        near_ = np.argsort(np.linalg.norm(way, axis=1))[:36]      # a skin seen from outside turns its front to the viewer where it is nearest to him, whatever the rest does
        if (unit(way[near_]) * s.normal(uv[near_])).sum() < 0:
            s = Surface(G[:, ::-1], closed)
    return s


def swept(path, section, up=(0, 0, 1), closed=False, ring=True, scale=None):
    """The Surface a cross-section makes along a path: section (n, 2) = (to the right of the way, up), counter-clockwise when it is a ring; up: a direction, or one a point of the path;
    scale: one number (or a pair) a point. u along the path, v round the section."""
    p = np.asarray(path, float)
    t = unit(np.roll(p, -1, 0) - np.roll(p, 1, 0)) if closed else unit(np.gradient(p, axis=0))
    u = np.broadcast_to(np.asarray(up, float), p.shape)
    side = unit(np.cross(t, u))
    u = np.cross(side, t)
    s = np.asarray(section, float)
    k = np.ones((len(p), 2)) if scale is None else np.broadcast_to(np.asarray(scale, float).reshape(len(p), -1), (len(p), 2))
    G = p[:, None] + side[:, None] * (s[None, :, :1] * k[:, None, :1]) + u[:, None] * (s[None, :, 1:] * k[:, None, 1:])
    return Surface(G[:, ::-1] if not ring else G, closed, ring) if not ring else Surface(G, closed, True)


# === panels =============================================================================================================================================================
class Hole:
    """An opening in a panel: its outline on the panel's (u, v), how deep its walls go, its rounded edge; floor: the material of its bottom (None: open); wall: its walls' material."""

    def __init__(self, outline, depth=0.012, edge=0.0008, floor=None, wall=None, arc=None):
        self.outline, self.depth, self.edge, self.floor, self.wall, self.arc = np.asarray(outline, float), depth, edge, floor, wall, arc


def _loop(surface, loop, edge, depth, arc, step, mat):
    """The rounded edge and the wall of one border (the panel on its left-hand side)."""
    n, a = outward(loop), np.radians(np.linspace(0, 90, arc + 1))
    rows = [(-edge * (1 - math.sin(x)), edge * (1 - math.cos(x)), edge * x) for x in a]
    d = [x for x in (edge + 0.0012, edge + 0.0035, edge + 0.008) if x < depth * 0.8] + [depth]
    while d[-1] - (d[-2] if len(d) > 1 else edge) > max(step, 0.008) * 1.8:
        d.insert(-1, (d[-1] + (d[-2] if len(d) > 1 else edge)) / 2)
    rows += [(0.0, x, edge * math.pi / 2 + x - edge) for x in d if x > edge]
    P, UV = [], []
    for off, down, along in rows:
        xy = loop + n * off
        P.append(surface.at(xy, -down))
        UV.append(loop + n * (along - edge))
    k, m = len(rows), len(loop)
    P, UV = np.stack(P), np.stack(UV)
    return strip(np.concatenate([P, P[:, :1]], 1), uv=np.concatenate([UV, UV[:, :1]], 1), mat=mat)


def _crossed(loop, ru, rv, step):
    """The closed loop with points added where it crosses rows that stand closer than step."""
    a, d = loop, np.roll(loop, -1, 0) - loop
    out = []
    lines = [r[1:-1][np.minimum(np.diff(r)[1:], np.diff(r)[:-1]) < 0.7 * step] for r in (ru, rv)]
    for p, v in zip(a, d):
        t = [0.0]
        for k in (0, 1):
            if abs(v[k]) > 1e-9:
                x = (lines[k] - p[k]) / v[k]
                t += x[(x > 1e-6) & (x < 1 - 1e-6)].tolist()
        t = np.sort(t)
        t = t[np.r_[True, np.diff(t) * np.linalg.norm(v) > 0.0004]]
        out.append(p + v * t[:, None])
    out = np.vstack(out)
    return out[np.linalg.norm(out - np.roll(out, 1, 0), axis=1) > 0.0002]


def panel(surface, outline, holes=(), edge=0.002, depth=0.010, step=0.010, corner=0.0, arc=4, mat="C_Plastic", points=None):
    """A part cut out of a surface: its front follows the surface with the lifts on it, every border rolls over with the radius `edge` and goes `depth` down.
    outline: closed (u, v) polygon, in metres on the surface; corner: rounds its corners (they need a radius over `edge`). holes: Hole or outlines. step: the mesh's size on the flats.
    Two panels whose outlines stand 0.6 to 1.5 mm apart make a real parting line."""
    holes = [h if isinstance(h, Hole) else Hole(h) for h in holes]
    o = rounded(outline, corner) if corner > 0 else np.asarray(outline, float)
    loops = [(o if area2(o) > 0 else o[::-1], edge, depth, mat)] + [(h.outline if area2(h.outline) < 0 else h.outline[::-1], h.edge, h.depth, h.wall or mat) for h in holes]
    loops = [(dense(l, step, True), e, d, w) for l, e, d, w in loops]
    bent_ = not isinstance(surface, Plane)
    if bent_:   # rows of points that follow the skin's own bends, and border points where the borders cross them
        low, high = loops[0][0].min(0), loops[0][0].max(0)
        ru, rv = surface.rows(0, step, low=low[0], high=high[0]), surface.rows(1, step, low=low[1], high=high[1])
        loops = [(_crossed(l, ru, rv, step), e, d, w) for l, e, d, w in loops]
    front = [l - outward(l) * e for l, e, _, _ in loops]
    low, high = front[0].min(0), front[0].max(0)
    # Points for the flats: a hexagonal net, rows along the borders and the seams where a lift asks for them.
    nx, ny = max(1, math.ceil((high[0] - low[0]) / step)), max(1, math.ceil((high[1] - low[1]) / (step * 0.866)))
    gx, gy = np.meshgrid(np.arange(nx + 1), np.arange(ny + 1))
    net = np.stack([low[0] + (gx + 0.5 * (gy % 2)) * step, low[1] + gy * step * 0.866], -1).reshape(-1, 2) if not bent_ else np.stack(np.meshgrid(ru, rv, indexing="ij"), -1).reshape(-1, 2)
    extra, lines = [], []
    rows = sorted({round(r, 5) for l in surface.lifts for r in l.rows})
    for r in rows:
        extra.append((dense(front[0], max(0.0025, min(step, 2.5 * r)), True), r))
    seams = [(c, closed, ds) for l in surface.lifts for c, closed, ds in l.lines]
    clear = [(l, True, 0.42 * step) for l in front]
    fine = []
    for curve, closed, ds in seams:
        c = evenly(curve, 0.003, closed)
        way = unit(np.roll(c, -1, 0) - np.roll(c, 1, 0)) if closed else unit(np.gradient(c, axis=0))
        n = np.stack([-way[:, 1], way[:, 0]], 1)
        fine += [c] + [c + s * d * n for d in ds for s in (1, -1)]
        clear.append((c, closed, ds[-1] + 0.35 * step))
    for loop, r in extra:
        fine.append(loop - outward(loop) * r)
    if extra:
        clear.append((front[0], True, extra[-1][1] + 0.35 * step))
    def sieve(p, tests):
        keep = inside(p, front[0])
        for h in front[1:]:
            lo, hi = h.min(0), h.max(0)
            some = np.flatnonzero(keep & (p >= lo).all(1) & (p <= hi).all(1))
            if len(some):
                keep[some[inside(p[some], h)]] = False
        p = p[keep]
        for curve, closed, d in tests:
            if not len(p):
                break
            lo, hi = np.min(curve, 0) - d, np.max(curve, 0) + d
            some = ((p >= lo) & (p <= hi)).all(1)
            far = np.ones(len(p), bool)
            if some.any():
                far[some] = near(p[some], curve, closed)[0] > d
            p = p[far]
        return p
    inner = [sieve(net, clear)]
    if fine:
        f = np.vstack(fine)
        f = sieve(f, [(l, True, 0.0004) for l in front])
        inner.append(f[np.unique(np.round(f / 0.0003).astype(np.int64), axis=0, return_index=True)[1]])
    if points is not None:
        inner.append(sieve(np.asarray(points, float), [(l, True, 0.0003) for l in front]))
    xy, t = triangulate(front, np.vstack(inner))
    made = [Geo(surface.at(xy), t, xy, mat)]
    for (l, e, d, w), a in zip(loops, [arc] + [h.arc or arc for h in holes]):
        made.append(_loop(surface, l, e, d, a, step, w))
    for h, (l, _, d, _) in zip(holes, loops[1:]):
        if h.floor:
            xy, t = triangulate([l[::-1]])
            made.append(Geo(surface.at(xy, -d), t, xy, h.floor))
    return Geo.join(made)


def plate(outline, thick, edge=0.0008, holes=(), step=0.012, corner=0.0, arc=3, mat="C_Plastic", lifts=()):
    """A flat piece seen from both sides, in face coordinates: its front at z = 0, its back at -thick."""
    half = panel(FLAT.lifted(*lifts) if lifts else FLAT, outline, [h if isinstance(h, Hole) else Hole(h, thick / 2, edge) for h in holes], edge, thick / 2, step, corner, arc, mat)
    for_back = panel(FLAT, outline, [Hole(h.outline if isinstance(h, Hole) else h, thick / 2, edge) for h in holes], edge, thick / 2, step, corner, arc, mat)
    return half + for_back.mirror(2, -thick / 2)


def block(w, h, d, corner=0.002, edge=0.001, dish=0.0, crown=0.0, step=0.006, mat="C_Plastic"):
    """A rounded block standing on a face: its top at z = d, its sides down to z = 0. dish: hollow in the middle of the top; crown: domed."""
    o = box2(w, h, max(corner, edge * 1.05))
    lift = Lift(lambda uv: (crown - dish) * np.clip(1 - (2 * uv[:, 0] / w) ** 2, 0, 1) * np.clip(1 - (2 * uv[:, 1] / h) ** 2, 0, 1))
    return panel(Plane(frame((0, 0, d), (0, 0, 1), (0, 1, 0)), [lift] if dish or crown else []), o, (), edge, d, step if dish or crown else max(step, 0.012), mat=mat)


# === sweeps and lathes ==================================================================================================================================================
def taper(foot, top, h, edge=0.002, arc=4, mat="C_Plastic"):
    """A block narrowing from the closed outline `foot` at z = 0 to `top` at z = h (equally many points, both counter-clockwise), its upper edge rounded: a mirror's foot, an armrest's end."""
    a, b = np.asarray(foot, float), np.asarray(top, float)
    k = (h - edge) / h
    rows = [np.c_[a + (b - a) * t * k, np.full(len(a), h * t * k)] for t in np.linspace(0, 1, max(2, int(h / 0.008) + 1))]
    for x in np.linspace(0, math.pi / 2, arc + 1)[1:]:
        rows.append(np.c_[offset(a + (b - a) * (k + (1 - k) * math.sin(x)), -edge * (1 - math.cos(x))), np.full(len(a), h - edge + edge * math.sin(x))])
    return strip(np.array(rows)[:, ::-1], closed=True, mat=mat) + sheet2(rows[-1][:, :2], mat=mat, z=h)


def sweep(path, section, up=(0, 0, 1), closed=False, step=None, ends="flat", scale=None, round_end=None, mat="C_Plastic"):
    """A solid (closed section, counter-clockwise: (to the right of the way, up)) along a path (n, 3), fine enough by its own points or by step. ends: flat, round or open; scale as swept's.
    Texture: u along the path, v round the section."""
    p = evenly(path, step, closed) if step else np.asarray(path, float)
    sec = np.asarray(section, float)
    sec = sec if area2(sec) > 0 else sec[::-1]
    k = np.ones((len(p), 2)) if scale is None else np.broadcast_to(np.asarray(scale, float).reshape(len(scale), -1), (len(scale), 2)).astype(float)
    if len(k) != len(p):
        x = np.linspace(0, 1, len(p))
        k = np.stack([np.interp(x, np.linspace(0, 1, len(k)), k[:, j]) for j in (0, 1)], 1)
    t = unit(np.roll(p, -1, 0) - np.roll(p, 1, 0)) if closed else unit(np.gradient(p, axis=0))
    u = np.broadcast_to(np.asarray(up, float), p.shape).copy()
    side = np.cross(t, u)
    bad = np.linalg.norm(side, axis=1) < 0.05
    if bad.any():   # the way runs along up: carry the last good side on
        good = np.flatnonzero(~bad)
        side[bad] = side[good[np.abs(np.flatnonzero(bad)[:, None] - good[None]).argmin(1)]] if len(good) else np.cross(t[bad], (1.0, 0.0, 0.0))
    side = unit(side - t * (side * t).sum(1, keepdims=True))
    u = np.cross(side, t)
    reach = np.abs(sec).max()
    if ends == "round" and not closed:
        r = min(0.35 * np.ptp(sec, axis=0).min(), 0.45 * lengths(p)[-1]) if round_end is None else round_end
        a = np.radians(np.linspace(0, 80, 6))
        s = lengths(p)
        keep = (s > r * 1.02) & (s < s[-1] - r * 1.02)
        def cap(i, sign):
            base = p[i] - sign * t[i] * r
            q = 1 - (r / reach) * (1 - np.cos(a))
            return [(base + sign * t[i] * r * math.sin(x), side[i], u[i], k[i] * f) for x, f in zip(a, q)]
        first, last = cap(0, -1)[::-1], cap(-1, 1)
        rows = first + [(p[i], side[i], u[i], k[i]) for i in np.flatnonzero(keep)] + last
        p, side, u, k = (np.array(x) for x in zip(*rows))
    G = p[:, None] + side[:, None] * (sec[None, :, :1] * k[:, None, :1]) + u[:, None] * (sec[None, :, 1:] * k[:, None, 1:])
    if closed:
        G = np.concatenate([G, G[:1]])
    vs, us = lengths(sec, True), np.r_[0, np.cumsum(np.linalg.norm(np.diff(G.mean(1), axis=0), axis=1))]
    uv = np.stack(np.meshgrid(us, vs, indexing="ij"), -1)
    body = strip(G, True, uv, mat)   # rows along the path x the ring counter-clockwise: outwards
    if closed or ends == "open":
        return body
    xy, tri = triangulate([sec])
    caps = []
    for i, sign in ((0, -1), (-1, 1)):
        q = p[i] + side[i] * (xy[:, :1] * k[i, 0]) + u[i] * (xy[:, 1:] * k[i, 1])
        caps.append(Geo(q, tri if sign < 0 else tri[:, ::-1], xy, mat))
    way = np.cross(side[0], u[0]) @ (p[1] - p[0])   # side x up points against the way
    return Geo.join([body] + [c if way < 0 else c.flip() for c in caps])


def pipe(path, radius, sides=12, **kw):
    """A round rod along a path; radius: one number or one a point."""
    r = np.asarray(radius, float)
    return sweep(path, circle(1.0, sides) * (float(r) if r.ndim == 0 else 1.0), scale=None if r.ndim == 0 else r, **kw)


def lathe(profile, sides=64, start=0.0, end=360.0, mat="C_Plastic", wobble=None):
    """A turned part in face coordinates (its axis z, out of the face): profile (n, 2) = (radius, z). Walking along the profile with the axis on the left and z up, the front is on the
    right: a knob runs from its foot outside up and in to the axis; a well from its rim inside down and in. wobble(angle, radius, z) -> radius: ribs, knurls."""
    p = np.asarray(profile, float)
    whole = abs(end - start) >= 359.999
    a = np.radians(np.linspace(start, end, sides + 1))
    r = np.repeat(p[:, :1], len(a), 1)
    if wobble is not None:
        r = wobble(a[None], r, p[:, 1:])
    G = np.stack([r * np.cos(a), r * np.sin(a), np.repeat(p[:, 1:], len(a), 1)], -1)
    if whole:
        G[:, -1] = G[:, 0]
    d, s = np.abs(np.diff(p, axis=0)), lengths(p)
    level = d[:, 1] < d[:, 0]            # across the axis: a flat piece of the texture; along it: the texture goes round
    cuts = np.r_[0, np.flatnonzero(level[1:] != level[:-1]) + 1, len(level)]
    parts = []
    for i, j in zip(cuts[:-1], cuts[1:]):
        g = G[i:j + 1]
        uv = g[..., :2] if level[i] else np.stack(np.broadcast_arrays(a[None] * p[i:j + 1, 0].mean(), s[i:j + 1, None]), -1)
        parts.append(strip(g, uv=uv, mat=mat).flip())
    return Geo.join(parts).sound()


def bent(points, r=0.002, arc=5):
    """A profile or a path of straight pieces with rounded corners: rounded(points, r, closed=False)."""
    return rounded(points, r, False, arc)


# === fields: solids that melt into each other ===========================================================================================================================
class Field:
    """A solid as a signed distance (metres, negative inside): Field(f) with f((n, 3)) -> (n,), and the box it lies in. Join, cut and melt them, then .mesh(voxel).
    a | b union, a & b what both have, a - b cut away; melt(b, r), cut(b, r): the same with the joint rounded by r. Radii under 1.5 voxels are lost."""

    def __init__(self, f, low, high):
        self.f, self.low, self.high = f, np.asarray(low, float), np.asarray(high, float)

    def __call__(self, P):
        return self.f(np.asarray(P, float))

    def __or__(self, o):
        return Field(lambda P: np.minimum(self.f(P), o.f(P)), np.minimum(self.low, o.low), np.maximum(self.high, o.high))

    def __and__(self, o):
        return Field(lambda P: np.maximum(self.f(P), o.f(P)), np.maximum(self.low, o.low), np.minimum(self.high, o.high))

    def __sub__(self, o):
        return Field(lambda P: np.maximum(self.f(P), -o.f(P)), self.low, self.high)

    def melt(self, o, r):
        """Union with a fillet of about r in the corner between them."""
        def f(P):
            a, b = self.f(P), o.f(P)
            h = np.maximum(4 * r - np.abs(a - b), 0) / (4 * r)
            return np.minimum(a, b) - h * h * r
        return Field(f, np.minimum(self.low, o.low) - r, np.maximum(self.high, o.high) + r)

    def cut(self, o, r=0.0005):
        """Cuts o away, the new edge rounded by about r."""
        def f(P):
            a, b = self.f(P), -o.f(P)
            h = np.maximum(4 * r - np.abs(a - b), 0) / (4 * r)
            return np.maximum(a, b) + h * h * r
        return Field(f, self.low, self.high)

    def meet(self, o, r=0.0005):
        """What both have, the edge between them rounded by about r."""
        return Field(self.cut(Field(lambda P: -o.f(P), o.low, o.high), r).f, np.maximum(self.low, o.low), np.minimum(self.high, o.high))

    def grow(self, by):
        """Thicker by `by` all round, edges rounded (thinner when negative)."""
        return Field(lambda P: self.f(P) - by, self.low - max(by, 0), self.high + max(by, 0))

    def at(self, f):
        """Put into a frame (4 x 4, no scale)."""
        f = np.asarray(f, float)
        R, o = f[:3, :3], f[:3, 3]
        corners = np.array([[(self.low, self.high)[i][0], (self.low, self.high)[j][1], (self.low, self.high)[k][2]] for i in (0, 1) for j in (0, 1) for k in (0, 1)]) @ R.T + o
        return Field(lambda P: self.f((P - o) @ R), corners.min(0), corners.max(0))

    def move(self, x=0.0, y=0.0, z=0.0):
        """Moved (metres)."""
        d = np.array([x, y, z], float)
        return Field(lambda P: self.f(P - d), self.low + d, self.high + d)

    def slope(self, P, h=2e-5):
        """The direction in which the distance grows: outwards on the skin."""
        e = np.eye(3) * h
        return np.stack([self.f(P + e[k]) - self.f(P - e[k]) for k in range(3)], 1) / (2 * h)

    def land(self, P, steps=5):
        """Points brought onto the skin along its slope: (points, outward normals)."""
        P = np.array(P, float)
        for _ in range(steps):
            g = self.slope(P)
            P -= g * (self.f(P) / np.maximum((g * g).sum(1), 0.05))[:, None]
        return P, unit(self.slope(P))

    def mesh(self, voxel=0.002, mat="C_Plastic", uv=None, turn=0.0):
        """The skin as triangles of about `voxel` (surface nets, then drawn onto the true skin). uv: a function of the points giving metres, or None for the box map."""
        B, low = 16, self.low - 2.5 * voxel
        blocks = np.maximum(np.ceil((self.high + 2.5 * voxel - low) / (B * voxel)).astype(int), 1)
        g = np.stack(np.meshgrid(*(np.arange(n) for n in blocks), indexing="ij"), -1).reshape(-1, 3)
        reach = 0.5 * B * voxel * math.sqrt(3) * 1.15 + voxel
        mid = low + (g + 0.5) * B * voxel
        near_ = np.concatenate([np.abs(self.f(mid[s:s + 200000])) for s in range(0, len(mid), 200000)]) < reach
        g = g[near_]
        big = np.array([int(b) * B + 4 for b in blocks], np.int64)
        code = lambda c: (c[..., 0] * big[1] + c[..., 1]) * big[2] + c[..., 2]
        c = np.stack(np.meshgrid(*[np.arange(B + 1)] * 3, indexing="ij"), -1)
        keys, places, quads = [], [], []
        for s in range(0, len(g), 48):
            some = g[s:s + 48]
            idx = some[:, None, None, None] * B + c[None]
            d = self.f((low + idx * voxel).reshape(-1, 3)).reshape(len(some), B + 1, B + 1, B + 1)
            neg = d < 0
            # Cells with both signs: the mean of where their edges cross.
            total, count = np.zeros((len(some), B, B, B, 3)), np.zeros((len(some), B, B, B))
            for axis in range(3):
                for p in (0, 1):
                    for q in (0, 1):
                        lo = [slice(p, B + p), slice(q, B + q)]
                        lo.insert(axis, slice(0, B))
                        hi = list(lo)
                        hi[axis] = slice(1, B + 1)
                        a, b = d[(slice(None), *lo)], d[(slice(None), *hi)]
                        cross = (a < 0) != (b < 0)
                        t = np.where(cross, a / np.where(cross, a - b, 1), 0)
                        other = [k for k in range(3) if k != axis]
                        total[..., axis] += t * cross
                        total[..., other[0]] += p * cross
                        total[..., other[1]] += q * cross
                        count += cross
            cell = np.stack(np.nonzero(count), 1)
            if len(cell):
                at = some[cell[:, 0]] * B + cell[:, 1:]
                keys.append(code(at + 1))
                places.append(low + (at + total[tuple(cell.T)] / count[tuple(cell.T)][:, None]) * voxel)
            for axis in range(3):
                one, two = (axis + 1) % 3, (axis + 2) % 3
                lo = [slice(0, B)] * 3
                hi = list(lo)
                hi[axis] = slice(1, B + 1)
                a, b = neg[(slice(None), *lo)], neg[(slice(None), *hi)]
                e = np.stack(np.nonzero(a != b), 1)
                if not len(e):
                    continue
                at = some[e[:, 0]] * B + e[:, 1:] + 1
                e1, e2 = np.zeros(3, int), np.zeros(3, int)
                e1[one], e2[two] = 1, 1
                q = np.stack([code(at - e1 - e2), code(at - e2), code(at), code(at - e1)], 1)
                quads.append(np.where(a[tuple(e.T)][:, None], q, q[:, ::-1]))
        if not keys:
            raise ValueError("the field has no skin in its box")
        keys, places, quads = np.concatenate(keys), np.concatenate(places), np.concatenate(quads)
        keys, first = np.unique(keys, return_index=True)
        i = np.minimum(np.searchsorted(keys, quads), len(keys) - 1)
        i = i[(keys[i] == quads).all(1)]
        P = places[first]
        for s in range(0, len(P), 200000):
            P[s:s + 200000] = self.land(P[s:s + 200000], 2)[0]
        # Each square cut along its shorter diagonal.
        short = np.linalg.norm(P[i[:, 0]] - P[i[:, 2]], axis=1) <= np.linalg.norm(P[i[:, 1]] - P[i[:, 3]], axis=1)
        T = np.vstack([np.where(short[:, None], i[:, [0, 1, 2]], i[:, [1, 2, 3]]), np.where(short[:, None], i[:, [0, 2, 3]], i[:, [1, 3, 0]])])
        geo = Geo(P, T, mat=mat).sound()
        return geo.boxed(turn) if uv is None else geo.like(UV=uv(geo.P))


def ball(r, centre=(0, 0, 0)):
    """A sphere."""
    c = np.asarray(centre, float)
    return Field(lambda P: np.linalg.norm(P - c, axis=1) - r, c - r, c + r)


def bar(w, h, d, r=0.002, centre=(0, 0, 0)):
    """A box w x h x d with rounded edges."""
    c, b = np.asarray(centre, float), np.array([w, h, d], float) / 2
    def f(P):
        q = np.abs(P - c) - (b - r)
        return np.linalg.norm(np.maximum(q, 0), axis=1) + np.minimum(q.max(1), 0) - r
    return Field(f, c - b, c + b)


def rod(a, b, ra, rb=None):
    """A round rod from a to b with round ends, its radius going from ra to rb."""
    a, b, rb = np.asarray(a, float), np.asarray(b, float), ra if rb is None else rb
    d = b - a
    def f(P):
        t = np.clip((P - a) @ d / (d @ d), 0, 1)
        return np.linalg.norm(P - a - t[:, None] * d, axis=1) - (ra + (rb - ra) * t)
    m = max(ra, rb)
    return Field(f, np.minimum(a, b) - m, np.maximum(a, b) + m)


def torus(R, a, b=None, z=0.0):
    """A ring round z: R to the middle of its section, the section's half width a (outwards) and half height b (along z)."""
    b = a if b is None else b
    def f(P):
        q = np.stack([np.hypot(P[:, 0], P[:, 1]) - R, P[:, 2] - z], 1)
        k0, k1 = np.linalg.norm(q / (a, b), axis=1), np.linalg.norm(q / (a * a, b * b), axis=1)
        return np.where(k1 > 1e-9, k0 * (k0 - 1) / np.maximum(k1, 1e-9), -min(a, b))
    return Field(f, (-R - a, -R - a, z - b), (R + a, R + a, z + b))


def _poly_distance(p, poly):
    d = near(p, poly, True)[0]
    return np.where(inside(p, poly), -d, d)


def slab(outline, z0, z1, edge=0.001):
    """A closed 2D outline drawn out from z0 to z1, its edges rounded."""
    o = np.asarray(outline, float)
    def f(P):
        q = np.stack([_poly_distance(P[:, :2], o) + edge, np.abs(P[:, 2] - (z0 + z1) / 2) - (z1 - z0) / 2 + edge], 1)
        return np.linalg.norm(np.maximum(q, 0), axis=1) + np.minimum(q.max(1), 0) - edge
    return Field(f, (*o.min(0), z0), (*o.max(0), z1))


def turned(profile, edge=0.0):
    """A solid of revolution round z: profile a closed outline of (radius, z), radius >= 0."""
    o = np.asarray(profile, float)
    m = o[:, 0].max()
    return Field(lambda P: _poly_distance(np.stack([np.hypot(P[:, 0], P[:, 1]), P[:, 2]], 1), o) - edge, (-m - edge, -m - edge, o[:, 1].min() - edge), (m + edge, m + edge, o[:, 1].max() + edge))


def along(path, radius):
    """A round rod along a polyline (radius: one number or one a point)."""
    p = np.asarray(path, float)
    r = np.broadcast_to(np.asarray(radius, float), (len(p),))
    d, l2 = np.diff(p, axis=0), np.maximum((np.diff(p, axis=0) ** 2).sum(1), 1e-18)
    def f(P):
        best = np.full(len(P), 1e9)
        for i in range(len(d)):
            t = np.clip((P - p[i]) @ d[i] / l2[i], 0, 1)
            best = np.minimum(best, np.linalg.norm(P - p[i] - t[:, None] * d[i], axis=1) - (r[i] + (r[i + 1] - r[i]) * t))
        return best
    return Field(f, (p - r[:, None]).min(0), (p + r[:, None]).max(0))


# === print ==============================================================================================================================================================
_FONTS = {}


def text(words, size, font="arialbd", mat="C_Legend", align="CENTER", z=0.00006):
    """A line of print as flat shapes in face coordinates, `size` the height of a capital (metres), a hair over the face (z). font: a file in C:/Windows/Fonts without .ttf (arial, arialbd,
    ariali, bahnschrift, segoeui, seguisb, consola, micross, trebucbd ...). The middle of the capitals stands at y = 0."""
    if font not in _FONTS:
        _FONTS[font] = [bpy.data.fonts.load(f"C:/Windows/Fonts/{font}.ttf"), None]
    def shapes(s, how):
        cu = bpy.data.curves.new("print", "FONT")
        cu.body, cu.font, cu.resolution_u, cu.align_x = s, _FONTS[font][0], 3, how
        ob = bpy.data.objects.new("print", cu)
        bpy.context.scene.collection.objects.link(ob)
        me = ob.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh()
        me.calc_loop_triangles()
        P, T = np.empty(len(me.vertices) * 3), np.empty(len(me.loop_triangles) * 3, np.int32)
        me.vertices.foreach_get("co", P)
        me.loop_triangles.foreach_get("vertices", T)
        bpy.data.objects.remove(ob)
        bpy.data.curves.remove(cu)
        return P.reshape(-1, 3), T.reshape(-1, 3)
    if _FONTS[font][1] is None:
        h = shapes("H", "LEFT")[0]
        _FONTS[font][1] = h[:, 1].max() - h[:, 1].min(), h[:, 1].min()
    cap, foot = _FONTS[font][1]
    P, T = shapes(words, align)
    xy = np.c_[P[:, 0], P[:, 1] - foot - cap / 2] * size / cap
    g = Geo(np.c_[xy, np.full(len(xy), z)], T, xy, mat)
    n = np.cross(g.P[g.T[:, 1]] - g.P[g.T[:, 0]], g.P[g.T[:, 2]] - g.P[g.T[:, 0]])[:, 2]
    return g.like(T=np.where((n < 0)[:, None], g.T[:, ::-1], g.T)).aged(0.3, 0)


def ribbon(line, width, closed=False, mat="C_Legend", z=0.00006):
    """A flat line of print along a 2D polyline."""
    p = np.asarray(line, float)
    d = unit(np.roll(p, -1, 0) - p) if closed else unit(np.diff(p, axis=0, append=(2 * p[-1:] - p[-2:-1])))
    b = np.roll(d, 1, 0) if closed else np.vstack([d[:1], d[:-1]])
    n = np.stack([-d[:, 1], d[:, 0]], 1) + np.stack([-b[:, 1], b[:, 0]], 1)
    n = n / np.maximum((n * n).sum(1, keepdims=True) / 2, 0.5)
    rows = np.stack([p + n * width / 2, p - n * width / 2])
    g = strip(np.dstack([rows, np.full(rows.shape[:2], z)]), closed, mat=mat)
    return g.aged(0.3, 0)


def icon(name, size, mat="C_Legend", width=None, z=0.00006):
    """A symbol of cabin_draw.ICONS as print, size its height in metres: """
    from cabin_draw import ICONS
    k, w = size / 2, width or size * 0.075
    out = []
    for i, (kind, pts) in enumerate(ICONS[name]):
        p = np.asarray(pts, float) * k
        out.append(sheet2(p, mat=mat, z=z) if kind == "fill" else ribbon(p, w, kind == "ring", mat, z + i * 2e-6))
    return Geo.join(out).aged(0.3, 0)


icon.__doc__ += "fuel, oil, temp, battery, beam, dip, left, right, hazard, brake, park, fan, screen, rear, wiper, washer, horn, lamp, fog, belt, up, down, power, recirc, snow, seat, lock."


def wrapped(flat, surface, u, v, spin=0.0, out=0.0):
    """Lays a flat Geo (print, a badge) onto a surface round (u, v), bending with it: its z becomes the height over the skin."""
    uv = moved2(flat.P[:, :2], u, v, spin)
    return flat.like(P=surface.at(uv, flat.P[:, 2] + out))


# === stitches ===========================================================================================================================================================
def stitches(surface, curve, pitch=0.0048, length=0.0036, thread=0.0006, double=0.0, lean=6.0, closed=False, seed=0, detail=1, mat="C_Thread", sink=0.35):
    """A seam's stitches as thread along a curve on a surface ((n, 2) coordinates). double: the distance of a second row (0.008 for a flat-felled double seam: put a groove between them).
    lean: degrees each stitch lies across the seam; sink: how deep its ends go in, in threads. About 60 triangles a stitch (detail 2: 170)."""
    rows = [0.0] if not double else [-double / 2, double / 2]
    out = []
    c = evenly(curve, 0.0015, closed)
    for r, off in enumerate(rows):
        way = unit(np.roll(c, -1, 0) - np.roll(c, 1, 0)) if closed else unit(np.gradient(c, axis=0))
        q = c + off * np.stack([-way[:, 1], way[:, 0]], 1)
        q = np.vstack([q, q[:1]]) if closed else q
        P, N = surface.at(q), surface.normal(q)
        out.append(thread_along(P, N, pitch, length, thread, lean, seed + r, detail, mat, sink))
    return Geo.join(out)


def thread_along(P, N, pitch=0.0048, length=0.0036, thread=0.0006, lean=6.0, seed=0, detail=1, mat="C_Thread", sink=0.35):
    """Stitches along a 3D polyline P with the skin's normals N there (Field.land gives both)."""
    P, N, s = np.asarray(P, float), np.asarray(N, float), lengths(P)
    n = max(1, int(s[-1] / pitch))
    rng = np.random.default_rng(seed)
    mid = (np.arange(n) + 0.5) * s[-1] / n + rng.normal(0, 0.03 * pitch, n)
    k, sides = (5, 6) if detail == 1 else (8, 8)
    t = np.linspace(-1, 1, k)
    at = mid[:, None] + t * length / 2
    pick = lambda X: np.stack([np.interp(at.ravel(), s, X[:, j]) for j in range(3)], 1).reshape(n, k, 3)
    Q, M = pick(P), unit(pick(N))
    way = unit(np.gradient(Q, axis=1))
    side = np.cross(M, way)
    lie = np.tan(np.radians(lean + rng.normal(0, 2.0, n)))[:, None, None]
    rise = thread * (0.42 - (sink + 0.42) * np.abs(t) ** 3.5)
    Q = Q + side * (t[None, :, None] * length / 2 * lie) + M * rise[None, :, None]
    way = unit(np.gradient(Q, axis=1))
    side = unit(np.cross(M, way))
    up = np.cross(way, side)
    r = thread / 2 * (1 - 0.25 * np.abs(t) ** 4)
    a = np.linspace(0, 2 * np.pi, sides, endpoint=False)
    ring = Q[:, :, None] + (side[:, :, None] * np.cos(a)[None, None, :, None] + up[:, :, None] * np.sin(a)[None, None, :, None]) * r[None, :, None, None]
    idx = np.arange(n * k * sides).reshape(n, k, sides)
    nxt = np.roll(idx, -1, 2)
    q = np.stack([idx[:, :-1], nxt[:, :-1], nxt[:, 1:], idx[:, 1:]], -1).reshape(-1, 4)
    T = np.vstack([q[:, [0, 1, 2]], q[:, [0, 2, 3]]])
    uv = np.stack(np.broadcast_arrays(at[:, :, None], a[None, None] * thread / 2), -1)
    g = Geo(ring, T, uv.reshape(-1, 2), mat)
    f = np.cross(g.P[T[:, 1]] - g.P[T[:, 0]], g.P[T[:, 2]] - g.P[T[:, 0]])
    middle = np.repeat(Q.reshape(-1, 3), sides, 0)
    if ((f * (g.P[T[:, 0]] - middle[T[:, 0]])).sum(1) < 0).mean() > 0.5:
        g = g.flip()
    return g.tint(np.repeat(rng.uniform(0.86, 1.0, n), k * sides)[:, None] * np.ones(3)).aged(0.3, 0)


# === fittings: things set into a panel ==================================================================================================================================
class Fitting:
    """Something that is let into a panel: geo in face coordinates (z = 0 the panel's skin) and the hole it needs (a 2D outline or a Hole, or None)."""

    def at(self, f):
        """Its Geo alone, set onto a frame without a hole."""
        return self.geo.at(f)

    def __init__(self, geo, hole=None):
        self.geo, self.hole = geo, hole if hole is None or isinstance(hole, Hole) else Hole(hole)


def fit(surface, placed):
    """Puts fittings on a surface: placed = [(fitting, u, v) or (fitting, u, v, spin)]. Returns (holes for panel(), their Geo in the car)."""
    holes, geo = [], []
    for item in placed:
        thing, u, v = item[:3]
        spin = item[3] if len(item) > 3 else 0.0
        geo.append(thing.geo.at(surface.frame(u, v, spin)))
        if thing.hole is not None:
            h = thing.hole if isinstance(thing.hole, Hole) else Hole(thing.hole)
            holes.append(Hole(moved2(h.outline, u, v, spin), h.depth, h.edge, h.floor, h.wall, h.arc))
    return holes, Geo.join(geo)


def _well(outline, depth, mat="C_Dark", floor=True, top=0.0):
    """The dark inside of an opening: walls from z = top down to -depth, and a floor."""
    o = np.asarray(outline, float)
    o = o if area2(o) > 0 else o[::-1]
    z = np.linspace(top, -depth, max(3, math.ceil(depth / 0.008) + 1))
    rows = np.stack([np.c_[o, np.full(len(o), k)] for k in z])
    walls = strip(rows[:, ::-1], True, mat=mat)   # seen from inside
    return walls + sheet2(o, mat=mat, z=-depth) if floor else walls


def vent(w, h, vanes=5, depth=0.045, tilt=-12.0, uprights=5, swing=8.0, frame_w=0.004, proud=0.0012, corner=0.004, chord=0.013, thick=0.0016, tab=True, mat="C_Plastic", vane=None, dark="C_Dark", seed=0):
    """An air vent, w x h over its frame: a rounded frame, level vanes that tilt (degrees, minus: the air goes down), upright ones behind them that swing, a thumb tab, a dark box behind.
    vanes 0: none (an open slot)."""
    rng = np.random.default_rng(seed)
    iw, ih = w - 2 * frame_w, h - 2 * frame_w
    ring = panel(Plane(frame((0, 0, proud), (0, 0, 1), (0, 1, 0))), box2(w, h, corner + frame_w * 0.5), [Hole(box2(iw, ih, max(corner * 0.6, 0.0012)), 0.010, 0.0008)], 0.0008, proud + 0.004, 0.012, mat=mat)
    parts = [ring, _well(box2(iw + 0.0008, ih + 0.0008, max(corner * 0.6, 0.0012)), depth, dark)]
    foil = lambda c, t: np.array([(-c / 2, 0), (-c / 2 + t * 0.25, -t * 0.38), (-c * 0.2, -t / 2), (c / 2 - t * 0.5, -t / 2), (c / 2 - t * 0.12, -t * 0.32), (c / 2, 0), (c / 2 - t * 0.12, t * 0.32), (c / 2 - t * 0.5, t / 2), (-c * 0.2, t / 2), (-c / 2 + t * 0.25, t * 0.38)])
    mid = -0.0015 - chord / 2
    for i in range(vanes):
        y = -ih / 2 + ih * (i + 0.5) / vanes
        a = math.radians(tilt + rng.uniform(-0.7, 0.7))
        s = foil(chord, thick) @ np.array([[math.cos(a), math.sin(a)], [-math.sin(a), math.cos(a)]])
        # section: (towards the driver, up); going to the right with y up, the right of the way is out of the face
        path = np.stack([np.linspace(-iw / 2, iw / 2, 4), np.full(4, y + rng.uniform(-0.0002, 0.0002)), np.full(4, mid)], 1)
        parts.append(sweep(path, s, up=(0, 1, 0), ends="open", mat=vane or mat))
        if tab and i == vanes // 2:
            parts.append(block(0.011, max(0.006, thick + 0.004), 0.0045, 0.0015, 0.0008, dish=0.0004, mat=vane or mat).move(0, y, mid + chord / 2 - 0.0025))
    for i in range(uprights):
        x = -iw / 2 + iw * (i + 0.5) / uprights
        a = math.radians(swing + rng.uniform(-1, 1))
        s = foil(chord * 1.3, thick) @ np.array([[math.cos(a), math.sin(a)], [-math.sin(a), math.cos(a)]])
        path = np.stack([np.full(3, x), np.linspace(ih / 2, -ih / 2, 3), np.full(3, mid - chord * 1.25)], 1)
        parts.append(sweep(path, s, up=(1, 0, 0), ends="open", mat=vane or mat).tint(0.8))
    return Fitting(Geo.join(parts), Hole(box2(w - 0.002, h - 0.002, corner + frame_w * 0.4), 0.004, 0.0005))


def round_vent(r, vanes=4, depth=0.040, tilt=-10.0, spin=0.0, ring_w=0.006, proud=0.003, mat="C_Plastic", ring=None, vane=None, dark="C_Dark"):
    """A round air vent of radius r over its ring: a turned ring, a ball-shaped barrel with vanes, a hub tab, dark behind."""
    ri = r - ring_w
    parts = [lathe(np.vstack([bent([(r, -0.004), (r, proud * 0.6), (r - ring_w * 0.45, proud), (ri, proud * 0.35), (ri - 0.0006, -0.008)], 0.0012, 4)]), 72, mat=ring or mat)]
    parts.append(lathe(bent([(ri - 0.0004, -0.003), (ri - 0.0022, -0.0022), (ri - 0.0032, -0.006), (ri - 0.0034, -0.020)], 0.0006, 3), 72, mat=mat))
    parts.append(_well(circle(ri - 0.0006, 72), depth, dark, top=-0.0078))
    inner = ri - 0.0033
    for i in range(vanes):
        y = -inner + 2 * inner * (i + 0.5) / vanes
        half = math.sqrt(max(inner ** 2 - y ** 2, 0))
        a = math.radians(tilt)
        s = box2(0.012, 0.0018, 0.0008, 3) @ np.array([[math.cos(a), math.sin(a)], [-math.sin(a), math.cos(a)]])
        parts.append(sweep(np.array([(-half, y, -0.010), (0, y, -0.010), (half, y, -0.010)]), s, up=(0, 1, 0), ends="open", mat=vane or mat))
    parts.append(sweep(np.array([(0, -inner, -0.013), (0, 0, -0.013), (0, inner, -0.013)]), box2(0.010, 0.002, 0.0008, 3), up=(1, 0, 0), ends="open", mat=vane or mat))
    parts.append(lathe(bent([(0.005, -0.010), (0.005, -0.0015), (0.0, -0.0008)], 0.0012, 4), 28, mat=vane or mat))
    return Fitting(Geo.join(parts).turn(-spin), Hole(circle(r - 0.001, 72), 0.004, 0.0005))


def button(w, h, proud=0.0025, corner=0.0015, edge=0.0007, dish=0.0003, gap=0.0006, depth=0.007, mat="C_Plastic", legend=None, dark="C_Dark"):
    """A push button in its opening. legend: a flat Geo (text(), icon()) printed on its face."""
    geo = block(w, h, proud + depth, corner, edge, dish, step=min(0.006, w / 6, h / 5), mat=mat).move(0, 0, -depth)
    if legend is not None:
        hollow = lambda P: dish * np.clip(1 - (2 * P[:, 0] / w) ** 2, 0, 1) * np.clip(1 - (2 * P[:, 1] / h) ** 2, 0, 1)
        geo = geo + legend.split(0.002).map(lambda P: P + np.stack([0 * P[:, 0], 0 * P[:, 0], proud - hollow(P)], 1))
    return Fitting(geo, Hole(box2(w + 2 * gap, h + 2 * gap, corner + gap), depth, 0.0005, dark))


def rocker(w, h, tilt=7.0, proud=0.003, edge=0.0008, gap=0.0006, depth=0.010, mat="C_Plastic", legend=None, lower=None, dark="C_Dark"):
    """A rocker switch: its face bent in the middle, the lower half pressed (tilt < 0: the upper). legend on its upper half, lower on its lower one (flat Geo)."""
    a = math.tan(math.radians(tilt))
    fold = Lift(lambda uv: -np.abs(uv[:, 1]) * 0.10 + uv[:, 1] * a * 0.8, lines=[(np.array([(-w, 0), (w, 0)], float), False, [0.0008, 0.002])])
    top = Plane(frame((0, 0, proud), (0, 0, 1), (0, 1, 0)), [fold])
    geo = panel(top, box2(w, h, edge * 1.6), (), edge, proud + depth * 0.8, 0.005, mat=mat)
    for g, y in ((legend, h * 0.24), (lower, -h * 0.24)):
        if g is not None:
            geo = geo + wrapped(g, top, 0, y)
    return Fitting(geo, Hole(box2(w + 2 * gap, h + 2 * gap, edge * 1.6 + gap), depth, 0.0005, dark))


def knob(r, h, ribs=28, rib=0.0005, edge=0.0008, taper=0.94, mark="line", skirt=0.0, mat="C_Plastic", mark_mat="C_Legend", turn=0.0, cap=None):
    """A turning knob of radius r standing h proud: ribbed or smooth side (ribs 0), a mark (line, dot, None), a skirt (a flat collar of that width), turned clockwise by `turn` degrees."""
    side = bent([(r, -0.002), (r * taper, h)] if not skirt else [(r + skirt, -0.002), (r + skirt, 0.0018), (r, 0.0022), (r * taper, h)], 0.0006, 3)
    side = dense(side, h / 6)
    top = bent([(r * taper, h * 0.86), (r * taper, h), (0.0, h)], edge, 4)
    prof = np.vstack([side[:-1][side[:-1, 1] < h * 0.86], top])
    def wobble(a, rr, z):
        k = np.clip((z - 0.0022) / 0.0012, 0, 1) * np.clip((h * 0.93 - z) / 0.0012, 0, 1) if ribs else 0 * z
        return rr - rib * k * (0.5 - 0.5 * np.cos(ribs * a)) ** 0.6 if ribs else rr
    g = lathe(prof, max(48, ribs * 8) if ribs else 56, mat=mat, wobble=wobble)
    if cap:
        g = g + lathe(bent([(r * taper * 0.72, h - 0.0002), (r * taper * 0.72, h + 0.0004), (0, h + 0.0004)], 0.0003, 3), 48, mat=cap)
    if mark == "line":
        g = g + sheet2(rect(-0.0005, r * 0.25, 0.0005, r * taper * 0.86, 0.0004), mat=mark_mat, z=h + 0.00046 if cap else h + 0.00006) + sheet2(rect(-0.0005, 0, 0.0005, h * 0.55, 0.0003), mat=mark_mat).turn(-90, (1, 0, 0)).turn(180, (0, 1, 0)).move(0, r * (1 + taper) / 2 + 0.00025, h * 0.25)
    elif mark == "dot":
        g = g + sheet2(circle(0.0009, 20, y=r * taper * 0.68), mat=mark_mat, z=h + 0.00006)
    return Fitting(g.turn(-turn), Hole(circle(r + skirt - 0.0008, 40), 0.004, 0.0004))


def screw(r=0.0035, h=0.0012, kind="cross", turn=20.0, mat="C_Steel", dark="C_Dark"):
    """A screw's head: cross, slot or hex (a socket)."""
    g = lathe(bent([(r, -0.001), (r, h * 0.35), (r * 0.72, h), (0.0, h)], r * 0.25, 4), 36, mat=mat)
    w = r * 0.24
    if kind == "hex":
        cut = sheet2(circle(r * 0.5, 6), mat=dark, z=h + 0.00005)
    else:
        cut = sheet2(rect(-r * 0.72, -w / 2, r * 0.72, w / 2, w * 0.3), mat=dark, z=h + 0.00005)
        if kind == "cross":
            cut = cut + sheet2(rect(-w / 2, -r * 0.72, w / 2, r * 0.72, w * 0.3), mat=dark, z=h + 0.00006)
    return Fitting(Geo.join([g, cut]).turn(turn), None)


def lock(r=0.0165, ring="C_Chrome", mat="C_Plastic", dark="C_Dark", key=False, turn=0.0):
    """An ignition or door lock: ring, barrel with the key's slot; key: a key stands in it."""
    parts = [lathe(bent([(r, -0.002), (r, 0.003), (r * 0.78, 0.0036), (r * 0.70, 0.0012), (r * 0.70, -0.003)], 0.0009, 4), 60, mat=ring),
             lathe(bent([(r * 0.68, -0.004), (r * 0.68, 0.0010), (0.0, 0.0010)], 0.0008, 4), 48, mat=ring)]
    slot = [sheet2(rect(-0.0048, -0.0011, 0.0048, 0.0011, 0.0006), mat=dark, z=0.00108)]
    if key:
        head = rounded([(-0.0085, 0.011), (-0.0120, 0.021), (-0.0095, 0.033), (0.0095, 0.033), (0.0120, 0.021), (0.0085, 0.011)], 0.0045)
        slot.append((plate(rect(-0.0042, -0.002, 0.0042, 0.013), 0.0021, 0.0003, mat=ring) + plate(head, 0.0060, 0.0016, [circle(0.0026, 24, y=0.0280)], mat=mat).move(0, 0, 0.0020)).turn(90, (1, 0, 0)).move(0, 0.0011, 0))
    return Fitting(Geo.join(parts) + Geo.join(slot).turn(-turn), Hole(circle(r - 0.001, 60), 0.003, 0.0004))


def stalk(path, r=0.0045, tip=0.030, tip_r=0.0075, flat=0.7, ring=True, square=0.0, mat="C_Plastic", grip=None, legend=None, toward=(0, 0, 1)):
    """A column stalk in the wheel's face coordinates (toward: where the driver is, z): a stem along a path (3D points, from the column out), its grip `tip` long at the end (radius tip_r, flattened by `flat` along the third axis; square: 0 an oval
    section, up to 1 a box), with a collar.
    legend: a flat Geo for the grip's face towards the driver (face coordinates, x along the grip)."""
    p = spline(path, 0.004)
    s = lengths(p)
    cut = np.searchsorted(s, s[-1] - tip)
    stem = pipe(p[: cut + 2], r, 16, mat=mat, ends="open")
    end = p[cut:]
    way = unit(end[-1] - end[0])
    k = np.interp(lengths(end) / max(lengths(end)[-1], 1e-9), [0, 0.12, 0.3, 1], [0.72, 0.92, 1.0, 0.97])
    if square:
        k = np.interp(lengths(end) / max(lengths(end)[-1], 1e-9), [0, 0.04, 1], [0.90, 1.0, 1.0])
    head = sweep(end, (circle(1.0, 28) if not square else box2(2, 2, 1 - 0.9 * square, 5)) * (tip_r, tip_r * flat), up=toward, scale=k, ends="round", round_end=0.0015 if square else 0.0022, mat=grip or mat)
    parts = [stem, head]
    if ring:
        parts.append(sweep(end[:3] - way * 0.0015, circle(1.0, 28) * (tip_r * 0.74, tip_r * flat * 0.74), up=toward, mat=mat))
    if legend is not None:
        middle = end[len(end) // 2]
        side = unit(np.cross(way, toward))
        out = np.cross(side, way) * (1 if np.cross(side, way) @ np.asarray(toward, float) > 0 else -1)
        x = way if way[0] > 0 else -way
        f = np.eye(4)
        f[:3, 0], f[:3, 1], f[:3, 2], f[:3, 3] = x, np.cross(out, x), out, middle + out * (tip_r * flat + 0.0001)
        parts.append(legend.at(f))
    return Geo.join(parts)


def grille(outline, hole=0.0011, pitch=0.0042, rings=None, depth=0.003, centre=(0, 0)):
    """The holes of a speaker's grille within an outline, for panel(holes=...): staggered rows, or rings = [(radius, count)] round `centre`. hole: their radius."""
    o = np.asarray(outline, float)
    if rings:
        p = np.vstack([circle(r, n, *centre, start=(i % 2) * 180.0 / n, end=(i % 2) * 180.0 / n + 360) if n > 1 else np.array([centre], float) for i, (r, n) in enumerate(rings)])
    else:
        low, high = o.min(0), o.max(0)
        gx, gy = np.meshgrid(np.arange(int((high[0] - low[0]) / pitch) + 2), np.arange(int((high[1] - low[1]) / (pitch * 0.866)) + 2))
        p = np.stack([low[0] + (gx + 0.5 * (gy % 2)) * pitch, low[1] + gy * pitch * 0.866], -1).reshape(-1, 2)
    p = p[inside(p, o)]
    p = p[near(p, o, True)[0] > hole * 2.2]
    return [Hole(circle(hole, 9, *q), depth, min(0.0003, hole * 0.3), "C_Dark", arc=1) for q in p]


# === dials ==============================================================================================================================================================
def swing(low, high, start, end):
    """The scale of an even gauge: value -> degrees clockwise from straight up, from (low, start) to (high, end)."""
    return lambda x: start + (np.asarray(x, float) - low) * (end - start) / (high - low)


def table(scale, *values):
    """The scale as car.needle() wants it: [[value, degrees], ...] at these values (an even scale needs its two ends)."""
    return [[float(v), float(scale(v))] for v in values]


class Picture:
    """A drawn face (a dial, a gauge panel, a display, legends): items in metres from its middle, x right, y up; drawn by cabin_draw.py at 3 x its size and written as
    Import/Cabin/Textures/<key>_<name>_BC.jpg (and _ORM.jpg), a surface of its own named <key>_<name>, texture coordinates 0 to 1.
    Colours: "#rrggbb" as the eye sees them (sRGB). rough: the roughness; an item may have its own."""

    def __init__(self, car, name, w, h, px=2048, back="#0e0e0f", rough=0.42, grain=0.0):
        k = 2 ** round(math.log2(max(h / w, 1e-3) * px))
        self.car, self.name, self.w, self.h = car, f"{car.key}_{name}", w, h
        self.said = {"px": [px, k], "mm": [w * 1000, h * 1000], "back": back, "rough": rough, "grain": grain, "items": []}

    def _add(self, **item):
        self.said["items"].append(item)
        return self

    def disc(self, x, y, r, colour, rough=None, rim=None, rim_w=0.0003):
        """A filled circle (rim: the colour of a line round it)."""
        return self._add(kind="disc", at=[x * 1e3, y * 1e3], r=r * 1e3, colour=colour, rough=rough, rim=rim, rim_w=rim_w * 1e3)

    def shape(self, outline, colour, rough=None, soft=0.0):
        """A filled outline; soft: its edge blurred by so many metres (a shadow, a glow)."""
        return self._add(kind="shape", points=(np.asarray(outline) * 1e3).round(4).tolist(), colour=colour, rough=rough, soft=soft * 1e3)

    def line(self, points, width, colour, closed=False):
        """A line of an even width along points (closed: back to the first)."""
        return self._add(kind="line", points=(np.asarray(points) * 1e3).round(4).tolist(), width=width * 1e3, colour=colour, closed=closed)

    def arc(self, x, y, r, a0, a1, width, colour):
        """A band from a0 to a1 (degrees clockwise from straight up), r its middle."""
        return self._add(kind="arc", at=[x * 1e3, y * 1e3], r=r * 1e3, a0=float(a0), a1=float(a1), width=width * 1e3, colour=colour)

    def ticks(self, x, y, r0, r1, angles, width, colour, taper=1.0):
        """Marks from radius r0 to r1 at angles (degrees clockwise from up); taper: their width at r0 against r1's."""
        return self._add(kind="ticks", at=[x * 1e3, y * 1e3], r0=r0 * 1e3, r1=r1 * 1e3, angles=np.atleast_1d(angles).astype(float).round(4).tolist(), width=width * 1e3, colour=colour, taper=taper)

    def words(self, s, x, y, size, colour, font="arialbd", turn=0.0, squeeze=1.0, spacing=0.0):
        """Print: size the height of a capital, turn clockwise, squeeze its width; font: a Windows font's file name, or "digital" (the square figures of 1980s dials), "stroke" (engraved)."""
        return self._add(kind="words", text=str(s), at=[x * 1e3, y * 1e3], size=size * 1e3, colour=colour, font=font, turn=turn, squeeze=squeeze, spacing=spacing * 1e3)

    def figures(self, x, y, r, values, scale, size, colour, font="arialbd", form="{:g}", turned=False, squeeze=1.0, skip=(), spacing=0.0, by=1.0):
        """The scale's numbers (value * by) on a circle of radius r (to their middles); turned: they lean with the scale."""
        for v in values:
            if v in skip:
                continue
            a = float(scale(v))
            self.words(form.format(round(v * by, 9)), x + r * math.sin(math.radians(a)), y + r * math.cos(math.radians(a)), size, colour, font, a if turned else 0.0, squeeze, spacing)
        return self

    def dial(self, x, y, r, scale, low, high, big, mid=None, small=None, colour="#e6e2d6", mark=0.13, width=0.016, figure=0.13, at=0.74, font="arialbd", form="{:g}", by=1.0, squeeze=1.0,
             turned=False, skip=(), zones=()):
        """A usual round scale in one call: marks every `big`, `mid` and `small` from low to high, their outer ends at radius r (metres), `mark` long and `width` wide (shares of r), numbers at
        the big ones (value * by), `figure` high, their middles at `at` (shares of r); zones = [(from, to, colour)] as bands under the marks. scale: swing(...). Returns table(scale, low, high)
        for car.needle()."""
        for v0, v1, c in zones:
            self.arc(x, y, r * (1 - mark * 0.30), scale(v0), scale(v1), r * mark * 0.60, c)
        rows = [(big, mark, width)] + ([(mid, mark * 0.78, width * 0.8)] if mid else []) + ([(small, mark * 0.55, width * 0.6)] if small else [])
        for i, (every, long, wide) in enumerate(rows):
            v = low + every * np.arange(int(round((high - low) / every)) + 1)
            for coarser, _, _ in rows[:i]:
                k = (v - low) / coarser
                v = v[np.abs(k - np.round(k)) > 1e-6]
            self.ticks(x, y, r * (1 - long), r, scale(v), r * wide, colour)
        self.figures(x, y, r * at, [v for v in low + big * np.arange(int(round((high - low) / big)) + 1) if v not in skip], scale, r * figure, colour, font, form, turned, squeeze, by=by)
        return table(scale, low, high)

    def icon(self, name, x, y, size, colour, width=None, turn=0.0):
        """A symbol (the names: cabin_lib.icon)."""
        return self._add(kind="icon", name=name, at=[x * 1e3, y * 1e3], size=size * 1e3, colour=colour, width=(width or size * 0.075) * 1e3, turn=turn)

    def uv(self, xy):
        """Texture coordinates of (n, 2) places on the picture, for faces of your own."""
        xy = np.atleast_2d(xy)
        return np.stack([xy[:, 0] / self.w + 0.5, 0.5 - xy[:, 1] / self.h], 1)

    def face(self, outline=None, holes=(), z=0.0, step=0.02, mat=None):
        """The picture as a flat face in its own coordinates (or the part of it within an outline), z out of the plate. Its material is C_<Name>."""
        o = box2(self.w, self.h) if outline is None else np.asarray(outline, float)
        g = sheet2(dense(o, step, True), holes, mat or self.mat, z, self.uv)
        return g.aged(0.25, 0.0)

    def done(self, lit=None, rough=1.0, mat=None):
        """Draws it, registers the surface and the car's material C_<Name>. lit: (r, g, b) or one number: how it shines at night (times its own colours)."""
        os.makedirs(os.path.join(CABIN, "Textures"), exist_ok=True)
        self.said["out"] = os.path.join(CABIN, "Textures", self.name)
        job = os.path.join(self.car.work, f"{self.name}.json")
        json.dump(self.said, open(job, "w", encoding="utf-8"))
        done = subprocess.run([shutil.which("python") or "python", os.path.join(HERE, "cabin_draw.py"), job], capture_output=True, text=True)
        if done.returncode:
            raise RuntimeError(done.stdout + done.stderr)
        add_surfaces({self.name: {"base": f"Textures/{self.name}_BC.jpg", "orm": f"Textures/{self.name}_ORM.jpg", "metres": 1.0, "mean": 1.0}})
        self.mat = mat or "C_" + "".join(w.capitalize() for w in self.name.split("_")[1:])
        if self.mat in self.car.looks and self.car.looks[self.mat]["extras"]["surface"] != self.name:
            raise ValueError(f"the picture's material {self.mat} is there already for another surface: name the picture (or that material) differently")
        plate_ = max(int(self.said["back"][k:k + 2], 16) / 255 for k in (1, 3, 5))
        self.car.material(self.mat, self.name, 1.0, rough=rough, lit=lit, ground=None if lit is None else 1.06 * ((plate_ + 0.055) / 1.055) ** 2.4)
        return self


def needle(length, tail=0.012, width=0.0022, tip=0.0008, thick=0.0010, hub=0.0065, hub_h=0.0035, lift=0.0035, mat="C_Needle", hub_mat="C_Dark", kind="bar"):
    """A needle in face coordinates, pointing straight up, turning about z: kind bar (a flat bar, slightly roofed), or rod (thin, round). lift: over the face; hub: its cap's radius (0: none).
    Give it to car.needle(gauge, frame, needle(...), scale) with the scale's degrees from straight up."""
    if kind == "rod":
        g = sweep(np.array([(0, -tail, lift), (0, length * 0.5, lift), (0, length, lift)]), circle(1.0, 10) * width / 2, up=(0, 0, 1), scale=np.array([1, 0.8, tip / width]), mat=mat)
    else:
        o = np.array([(-width / 2, -tail), (width / 2, -tail), (width / 2, length * 0.12), (tip / 2, length), (-tip / 2, length), (-width / 2, length * 0.12)])
        roof = Lift(lambda uv: thick * 0.35 * (1 - np.clip(np.abs(uv[:, 0]) / (width / 2), 0, 1)), lines=[(np.array([(0, -tail), (0, length)]), False, [width * 0.25])])
        g = panel(Plane(frame((0, 0, lift + thick), (0, 0, 1), (0, 1, 0)), [roof]), o, (), min(0.00025, tip * 0.3), thick, 0.006, 0.0, 2, mat)
    if hub:
        g = g + lathe(bent([(hub, lift * 0.35), (hub, lift + hub_h * 0.75), (hub * 0.86, lift + hub_h), (0, lift + hub_h)], 0.0008, 4), 40, mat=hub_mat)
    return g.aged(0.0, 0.0)


def tube(r, depth, lip=0.0025, flare=0.0, sides=72, mat="C_Dark", ring=None, ring_w=0.003, proud=0.0015):
    """A dial's well: the wall from the skin (z = 0) down to the face at -depth (its radius there r, r + flare at the top), and a turned ring round it (ring: its material)."""
    g = lathe(dense(np.array([(r + flare, 0.0), (r, -depth)]), 0.004), sides, mat=mat)
    if ring:
        g = g + lathe(bent([(r + flare + ring_w, -0.002), (r + flare + ring_w, proud * 0.7), (r + flare + ring_w * 0.5, proud), (r + flare, proud * 0.4), (r + flare - 0.0002, -lip)], 0.0009, 4), sides, mat=ring)
    return g


# === steering wheel =====================================================================================================================================================
class Stub:
    """Where a spoke meets the rim: the leather runs down it. angle: degrees counter-clockwise from the right (x); reach: the leather's end, from the hub; width at its end, thick;
    flare: how round it opens into the rim; z: the spoke's height over the rim's middle there (minus: away from the driver)."""

    def __init__(self, angle, reach=0.120, width=0.040, thick=0.012, flare=0.016, z=0.0):
        self.angle, self.reach, self.width, self.thick, self.flare, self.z = angle, reach, width, thick, flare, z


def rim(radius=0.185, a=0.0155, b=0.0150, stubs=(), waves=(0, 0.0), bulges=(), flat=None, voxel=0.0019, seam=40.0, stitch=True, pitch=0.0052, thread=0.0008, band=0.011, mat="C_Wheel", thread_mat="C_Thread", seed=1):
    """A steering wheel's rim in face coordinates (hub at the origin, z towards the driver): radius outside, section half width a (outwards) and half height b (along z), leather running into
    the stubs, finger waves behind (count, height), bulges = [(angle, size, half angle)] for thumb rests, flat: the height of a flattened bottom (the distance of its middle from the hub).
    seam: where the leather is sewn, degrees from the inner side towards the driver; stitches there. band: the width of the strip that closes the leather on each spoke (0: none). Returns (Geo, the Field: .land() puts other things onto it)."""
    R = radius - a
    turns = [(math.cos(math.radians(q.angle)), math.sin(math.radians(q.angle)), q) for q in stubs]

    def shape(P):
        """The leather's skin as one section everywhere: how deep a place lies inside the wheel's outline (rim and sleeves, their corners filleted in the wheel's plane) tells how far it is
        from the edge; the thickness goes over from the rim's oval to the spoke's flat box along the spoke."""
        th, rho = np.arctan2(P[:, 1], P[:, 0]), np.hypot(P[:, 0], P[:, 1])
        Rt, aa, bb = np.full(len(P), R), np.full(len(P), a), np.full(len(P), b)
        if flat is not None:
            down = np.maximum(-np.sin(th), 1e-3)
            line = (flat - a) / down
            h = np.maximum(0.03 - np.abs(Rt - line), 0) / 0.03
            Rt = np.minimum(Rt, line) - h * h * 0.0075
        for angle, size, wide in bulges:
            k = np.exp(-(((np.degrees(th) - angle + 180) % 360 - 180) / wide) ** 2)
            aa, bb = aa + size * k, bb + size * 0.8 * k
        if waves[0]:                                                       # finger waves, on the far side only
            bb = bb + waves[1] * (0.5 + 0.5 * np.cos(waves[0] * th)) * np.clip(-P[:, 2] / b, 0, 1)
        d, z, p = np.abs(rho - Rt) - aa, P[:, 2].copy(), np.full(len(P), 2.0)
        for c, e, q in turns:
            x, y = P[:, 0] * c + P[:, 1] * e, np.abs(P[:, 1] * c - P[:, 0] * e)
            strip_ = np.maximum(np.maximum(y - q.width / 2, q.reach + (0.35 * band if band else 0) - x), x - R)
            k = 1.2 * q.flare * np.clip((Rt + 0.15 * a - rho) / (0.9 * a), 0, 1) + 1e-6
            h = np.maximum(k - np.abs(d - strip_), 0) / k
            d = np.minimum(d, strip_) - h * h * k / 4
            m = np.clip((Rt - 0.05 * a - x) / (0.95 * a + 0.9 * q.flare), 0, 1)
            m = m * m * (3 - 2 * m) * np.clip(1 - (y - q.width / 2) / (0.8 * q.flare), 0, 1) * (x > 0)
            bb, z, p = bb * (1 - m) + q.thick / 2 * m, z - q.z * m, p + 4 * m
        u_, v_ = np.maximum(aa + d, 0) / aa, np.abs(z) / bb
        k0 = np.maximum((u_ ** p + v_ ** p) ** (1 / p), 1e-6)
        slope = np.hypot((u_ / k0) ** (p - 1) / aa, (v_ / k0) ** (p - 1) / bb)
        return 0.9 * np.maximum((k0 - 1) / np.maximum(slope, 1e-3), -np.minimum(aa, bb))
    m = radius + 0.004 + max([x[1] for x in bulges], default=0)
    deep = max([0.0] + [-s.z + s.thick / 2 - b for s in stubs])
    f = Field(shape, (-m, -m, -b - 0.004 - waves[1] - deep), (m, m, b + 0.004))
    def uv(P):
        th, rr = np.arctan2(P[:, 1], P[:, 0]), np.hypot(P[:, 0], P[:, 1])
        return np.stack([th * radius, np.arctan2(P[:, 2], rr - R) * (a + b) / 2], 1)
    g = f.mesh(voxel, mat, uv)
    bands = []
    if band:
        for q in stubs:   # a strip of leather closes the end, as on real wheels: its clean edges also hide the coarse mesh's
            o = box2(q.width + 0.0011, q.thick + 0.0011, min(q.thick * 0.42, 0.0048), 5)
            c, d = math.cos(math.radians(q.angle)), math.sin(math.radians(q.angle))
            bands.append(plate(o, band, 0.0011, arc=4, mat=mat).at(np.array([[d, 0, -c, c * (q.reach - 0.0012)], [-c, 0, -d, d * (q.reach - 0.0012)], [0, 1, 0, q.z], [0, 0, 0, 1.0]])))
    # The texture's ends: where the angle jumps from +180 to -180 degrees, and on the stubs, which take the flat map along the spoke.
    rr = np.hypot(g.P[:, 0], g.P[:, 1])
    tri_r = rr[g.T].min(1)
    on = tri_r < R - a * 0.95
    P, T, UV = [g.P], g.T.copy(), [g.UV]
    A, C, n = [g.A], [g.C], len(g.P)
    for k, s in enumerate(stubs):
        c, d = math.cos(math.radians(s.angle)), math.sin(math.radians(s.angle))
        mid = g.P[g.T].mean(1)
        rows = np.flatnonzero(on & (mid[:, 0] * c + mid[:, 1] * d > 0) & (np.abs(-mid[:, 0] * d + mid[:, 1] * c) < s.width))
        used, local = np.unique(g.T[rows], return_inverse=True)
        p = g.P[used]
        across = -p[:, 0] * d + p[:, 1] * c
        P.append(p)
        UV.append(np.stack([p[:, 0] * c + p[:, 1] * d, across + np.sign(p[:, 2] - s.z) * 0.004 + k * 0.13], 1))
        A.append(g.A[used])
        C.append(g.C[used])
        T[rows] = local.reshape(-1, 3) + n
        n += len(used)
    g = Geo(np.vstack(P), T, np.vstack(UV), C=np.vstack(C), A=np.vstack(A), mat=mat)
    for axis, period in ((0, 2 * math.pi * radius), (1, math.pi * (a + b))):
        v = g.UV[g.T][:, :, axis]
        jump = (v.max(1) - v.min(1)) > period / 2
        if jump.any():
            rows = np.flatnonzero(jump)
            q = g.T[rows]
            low = v[rows] < 0
            extra = np.unique(q[low])
            where = np.full(len(g.P), -1)
            where[extra] = np.arange(len(extra)) + len(g.P)
            t = g.T.copy()
            t[rows] = np.where(low, where[q], q)
            uvx = g.UV[extra].copy()
            uvx[:, axis] += period
            g = Geo(np.vstack([g.P, g.P[extra]]), t, np.vstack([g.UV, uvx]), C=np.vstack([g.C, g.C[extra]]), A=np.vstack([g.A, g.A[extra]]), mat=mat)
    parts = [g] + bands
    if stitch:
        # The seam runs between the spokes, on the inner side; each run ends where the leather opens into a stub.
        gaps = sorted((s.angle % 360, math.degrees(math.asin(min((s.width / 2 + s.flare * 0.9) / (R - a), 1)))) for s in stubs)
        runs = [(gaps[i][0] + gaps[i][1], gaps[(i + 1) % len(gaps)][0] - gaps[(i + 1) % len(gaps)][1] + (360 if i == len(gaps) - 1 else 0)) for i in range(len(gaps))] if gaps else [(0, 360)]
        c, d = math.cos(math.radians(seam)), math.sin(math.radians(seam))
        lines = []
        for a0, a1 in runs:
            th = np.radians(np.linspace(a0, a1, max(8, int((a1 - a0) / 0.4))))
            r0 = R if flat is None else np.array([R] * len(th))
            q = np.stack([(r0 - a * c) * np.cos(th), (r0 - a * c) * np.sin(th), np.full(len(th), b * d)], 1)
            q, n = f.land(q)
            lines.append(q)
            parts.append(thread_along(q - n * 0.0005, n, pitch, pitch * 0.72, thread, 14.0, seed, 2, thread_mat, 0.45))   # down in the seam's groove (0.7 mm deep, below)
        # The seam itself: the leather's two edges sink in along it.
        g = parts[0]
        P = g.P.copy()
        cand = np.flatnonzero(np.hypot(P[:, 0], P[:, 1]) < R + a * 0.2)
        dist = np.full(len(P), 1.0)
        tree = _tree_of(np.vstack(lines))
        for i in cand:
            dist[i] = tree.find(P[i])[2]
        g_ = f.slope(P[cand])
        P[cand] -= unit(g_) * (0.0007 * np.exp(-(dist[cand] / 0.0016) ** 2))[:, None]
        parts[0] = g.like(P=P, C=g.C * (1 - 0.35 * np.exp(-(dist / 0.0013) ** 2))[:, None])
    return Geo.join(parts), f


def star(arms, hub=0.045, fillet=0.02):
    """The outline of a wheel's spokes round their hub (radius hub): arms = [(angle, reach, width at the hub, width at the end)], angle counter-clockwise from the right; `fillet` rounds
    the corners between a spoke and the hub."""
    arms = sorted(arms, key=lambda q: q[0] % 360)
    out = []
    for i, (angle, reach, w0, w1) in enumerate(arms):
        c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
        side = []
        a, d = np.array([hub, w0 / 2]), unit((reach - hub, (w1 - w0) / 2))
        n = np.array([-d[1], d[0]])
        p = a + n * fillet
        k = p @ d
        t = -k + math.sqrt(max(k * k - p @ p + (hub + fillet) ** 2, 0))
        m = p + d * t                                                   # the fillet's middle: `fillet` off the spoke's side, hub + fillet off the hub's middle
        on_side, on_hub = m - n * fillet, m * hub / (hub + fillet)
        a0, a1 = math.atan2(*(on_side - m)[::-1]), math.atan2(*(on_hub - m)[::-1])
        a1 = a1 + 2 * math.pi if a1 - a0 < -math.pi else a1 - 2 * math.pi if a1 - a0 > math.pi else a1
        arc = m + fillet * np.stack([np.cos(np.linspace(a0, a1, 12)), np.sin(np.linspace(a0, a1, 12))], 1)
        left = np.vstack([[(reach, w1 / 2)], arc]) if on_side[0] < reach else np.array([(reach, w1 / 2), on_hub])
        whole = np.vstack([(left * (1, -1))[::-1], left])
        out.append(whole @ np.array([[c, s], [-s, c]]))
    full = []
    for i, piece in enumerate(out):
        full.append(piece)
        b0, b1 = piece[-1], out[(i + 1) % len(out)][0]
        a0, a1 = math.atan2(b0[1], b0[0]), math.atan2(b1[1], b1[0])
        a1 = a1 + 2 * math.pi if a1 <= a0 else a1
        if a1 - a0 < 2 * math.pi - 1e-3:
            full.append(circle(hub, max(2, int((a1 - a0) / 0.12)), start=math.degrees(a0), end=math.degrees(a1))[1:-1])
    return np.vstack(full)


def spokes(arms, hub=0.045, fillet=0.02, thick=0.005, edge=0.0008, dish=0.0, end=0.0, holes=(), mat="C_Spoke"):
    """A wheel's spokes cut from plate, in the wheel's face coordinates: arms and fillet as star()'s; the plate's front lies at z = end where the leather begins and `dish` deeper at the hub.
    holes: 2D outlines cut through it (circles, slots)."""
    o = star(arms, hub, fillet)
    reach = min(a[1] for a in arms)
    g = plate(o, thick, edge, [Hole(h, thick, edge) for h in holes], 0.006, mat=mat).split(0.006)
    def bend(P):
        k = np.clip((np.hypot(P[:, 0], P[:, 1]) - hub * 0.8) / (reach - hub * 0.8), 0, 1)
        return P + np.stack([0 * k, 0 * k, end - dish * (1 - k * k * (3 - 2 * k))], 1)
    return g.map(bend)


def mirror(outline, depth=0.030, lip=0.0035, bezel=0.0016, stem=None, stem_r=0.0055, ball=0.011, foot=None, mat="C_Plastic"):
    """A rear-view mirror in face coordinates: the glass at z = 0 (outline: the housing's own, counter-clockwise, convex), a rounded lip `lip` wide standing `bezel` proud of it, the domed
    housing behind. stem: a path in the same coordinates from the ball behind the housing to the foot on the windscreen or the roof (into(frame, point) gives it); foot: a radius for the
    round plate there. Returns (Geo, the glass's outline for car.glass())."""
    o = dense(np.asarray(outline, float), 0.004, True)
    middle = o.mean(0)
    glass = offset(o, -lip)
    rows = [np.c_[offset(o, -lip - 0.0002), np.full(len(o), -0.0008)], np.c_[offset(o, -lip), np.full(len(o), bezel * 0.45)]]
    for k in np.linspace(0, math.pi / 2, 5):
        rows.append(np.c_[offset(o, -lip * 0.75 * math.cos(k) ** 1.0 * (1 - k / (math.pi / 2))), np.full(len(o), bezel * math.cos(k * 0.9))])
    for k in np.linspace(0, 1, 16)[1:]:
        t = k * math.pi / 2
        s = math.cos(t) ** 0.55
        rows.append(np.c_[middle + (o - middle) * max(s, 0.0), np.full(len(o), -0.004 - (depth - 0.004) * math.sin(t) ** 1.25)])
    rows = np.array([[(*p, 0) if len(p) == 2 else p for p in r] for r in rows])
    s = np.cumsum(np.r_[0, np.linalg.norm(np.diff(rows, axis=0), axis=2).mean(1)])
    body = strip(rows, closed=True, mat=mat).boxed().sound()
    parts = [body]
    if stem is not None:
        path = np.asarray(stem, float)
        parts.append(lathe(bent([(ball * 0.95, -0.003), (ball * 1.05, 0.004), (ball * 0.72, 0.010), (ball * 0.6, 0.0125)], 0.002), 32, mat=mat).at(frame(path[0], path[1] - path[0], (0, 1, 0))))
        parts.append(pipe(spline(path, 0.004), stem_r, 20, ends="round", mat=mat))
        parts.append(lathe(bent([(0.0, -ball), (ball * 0.7, -ball * 0.72), (ball, 0), (ball * 0.7, ball * 0.72), (0.0, ball)], ball * 0.6, 6), 28, mat=mat).at(frame(path[0] + unit(path[1] - path[0]) * ball * 0.9, path[1] - path[0], (0, 1, 0))))
        if foot:
            parts.append(lathe(bent([(foot, -0.001), (foot, 0.0025), (foot * 0.55, 0.006), (stem_r, 0.012)], 0.002), 40, mat=mat).at(frame(path[-1], path[-2] - path[-1], (0, 1, 0))))
    return Geo.join(parts), glass


def visor(w, h, thick=0.016, corner=0.022, piping=0.0016, mat="C_Lining", pipe_mat=None):
    """A sun visor in face coordinates, its middle at the origin: two padded skins, a welded or piped edge."""
    o = box2(w, h, corner, 8)
    side = panel(Plane(np.eye(4), [pad(o, thick / 2, thick * 1.4), wave(0.0004, 0.16, 5)]), o, (), 0.0008, 0.0012, 0.008, mat=mat)
    edge = pipe(np.c_[evenly(o, 0.004, True), np.zeros(len(evenly(o, 0.004, True)))], piping, 10, up=(0, 0, 1), closed=True, mat=pipe_mat or mat)
    return side + side.turn(180, (0, 1, 0)) + edge


def visor_under(car, node, inner, outer, back, front, thick=0.016, gap=0.0025, band=0.0095, mat="C_Visor", tone=0.74, rod="C_Small", under=("Cabin_Roof", "Cabin_Lining"), clear=0.0, seed=5):
    """A sun visor folded up under the roof, over the box of the plan from x = inner (near the car's middle) to outer (the door's end), y = back to front: a stiff padded board, bent as little as it takes to
    hang `gap` under everything that is in the nodes `under` by now (the lining, the header; so call it after them). A flat board could not: a lining falls 10 to 40 mm towards the pillar over a visor's
    length, and where the board ran into it the two cloths melted into each other in a wavy line. Its border is a bound band, `tone` as light as the rest, sewn on; it turns on a rod whose outer end goes up
    into a rosette in the lining and whose inner end lies in a clip. Round its outline the skins over it get a fine mesh, or the baked occlusion could not draw the gap. clear: how far under the lining the
    front edge must stay besides (metres), for a header with a lip."""
    s_, w, h = 1.0 if outer > inner else -1.0, abs(outer - inner), front - back
    # The visor's own coordinates: u from the car's middle outwards, v from the front backwards, z down towards the driver.
    o = rounded([(-w / 2, -h / 2), (w / 2 - 0.004, -h / 2), (w / 2, h / 2), (-w / 2 + 0.006, h / 2)], [0.021, 0.019, 0.034, 0.040], True, 8)
    o = o if area2(o) > 0 else o[::-1]
    plan = lambda uv: np.stack([inner + s_ * (uv[:, 0] + w / 2), front - (uv[:, 1] + h / 2)], 1)
    P, T, k = [], [], 0
    for n in under:
        g = Geo.join(car.nodes[n]["geo"]) if n in car.nodes else None
        if g is not None and len(g.T):
            P, T, k = P + [g.P], T + [g.T + k], k + len(g.P)
    tree = BVHTree.FromPolygons(np.vstack(P).tolist(), np.vstack(T).tolist())
    def over(x, y):
        hit = tree.ray_cast(Vector((x, y, car.eye[2] - 0.10)), Vector((0, 0, 1)), 0.6)
        return (np.nan, None) if hit[0] is None else (hit[0].z, np.array(hit[1]))
    swell = pad(o, thick / 2, thick * 1.4)
    uv = np.stack(np.meshgrid(np.linspace(-w / 2, w / 2, 45), np.linspace(-h / 2, h / 2, 21), indexing="ij"), -1).reshape(-1, 2)
    uv = uv[inside(uv, offset(o, 0.0004))]
    roof = np.array([over(*q)[0] for q in plan(uv)])
    uv, roof = uv[~np.isnan(roof)], roof[~np.isnan(roof)]
    room = roof - gap - swell(uv) - clear * np.clip(1 - (uv[:, 1] + h / 2) / 0.02, 0, 1)
    def terms(uv):
        a, b = 2 * uv[:, 0] / w, 2 * uv[:, 1] / h
        return np.stack([np.ones(len(a)), a, b, a * a, a * b, b * b, a ** 3, a * a * b, a ** 4], 1)
    # The highest smooth board under it: least squares that count what stands over the line a thousand times, then down by what is left.
    A, k, stiff = terms(uv), np.zeros(9), np.diag([0, 0, 0, 0.02, 0.02, 0.3, 1.0, 0.3, 1.0]) * len(uv) * 0.05
    weight = np.ones(len(uv))
    for _ in range(80):
        k = np.linalg.solve(A.T @ (A * weight[:, None]) + stiff, A.T @ (weight * room))
        weight = 0.5 * weight + 0.5 * np.where(A @ k > room, 1000.0, 1.0)
    k[0] -= (A @ k - room).max()
    air = roof - A @ k
    log(f"visor from x {inner:+.3f} to {outer:+.3f}: its middle {1000 * air.min():.1f} to {1000 * air.max():.1f} mm under the roof ({1000 * np.median(air):.1f} in the middle), bent by {1000 * (np.ptp((terms(uv)[:, 3:] @ k[3:]))):.1f} mm")
    def lay(P):
        """From the visor's own coordinates into the car."""
        uv, e = P[:, :2], 1e-4
        z = terms(uv) @ k
        du, dv = (terms(uv + (e, 0)) @ k - z) / e, (terms(uv + (0, e)) @ k - z) / e
        n = unit(np.stack([-du * s_, dv, np.ones(len(uv))], 1))
        return np.c_[plan(uv), z] - n * P[:, 2:]
    into_car = lambda g: g.map(lay) if s_ > 0 else g.map(lay).flip()
    line = offset(o, -band)
    skin = FLAT.lifted(swell, groove(line, 0.0011, 0.0016, True), wave(0.0005, 0.13, seed), creases([[(w * 0.28, -h * 0.40), (w * 0.33, -h * 0.20)], [(-w * 0.36, h * 0.18), (-w * 0.30, h * 0.36)]], 0.0005, 0.006))
    made = panel(skin, offset(line, -0.0002), (), 0.0005, 0.0010, 0.009, mat=mat).shift_uv(0.11 * seed, 0.07 * seed, 90)
    made += panel(skin, o, [Hole(offset(line, 0.0002), 0.0010, 0.0005)], 0.0008, 0.0012, 0.009, mat=mat).shift_uv(0.05, 0.13).tint(tone)
    back_ = (o * (-1, 1))[::-1]                                                       # the upper skin, turned over
    made += panel(FLAT.lifted(pad(back_, thick / 2, thick * 1.4)), back_, (), 0.0008, 0.0012, 0.014, mat=mat).turn(180, (0, 1, 0)).tint(tone)
    ring = evenly(o, 0.004, True)
    made += pipe(np.c_[ring, np.zeros(len(ring))], 0.0017, 10, up=(0, 0, 1), closed=True, mat=mat).tint(tone * 0.92)
    made += stitches(skin, offset(o, -band + 0.0027), 0.0056, 0.0039, 0.00065, closed=True, seed=seed, mat=mat, sink=0.55).tint(tone * 0.98)
    # The rod: out of the front edge's outer end and up into its rosette; at the inner end a stub in a clip.
    v0 = -h / 2 + 0.0085
    def upright(u, v):
        q = plan(np.array([[u, v]]))[0]
        z, n = over(*q)
        return None if n is None else (np.array([*q, z]), n if n[2] < 0 else -n)
    end = upright(w / 2 + 0.0150, v0 + 0.002)
    if end is not None:
        a, b = lay(np.array([[w / 2 - 0.012, v0, 0.0], [w / 2 + 0.0060, v0, 0.0]]))
        top, n = end
        knee = np.array([top[0], top[1], min(b[2], top[2] - 0.004)])
        car.add(node, pipe(rounded(np.array([a, b, knee, top + (0, 0, 0.006)]), [0, 0, 0.0045, 0], False, 6), 0.0033, 14, up=(0, 1, 0), mat=rod), 0.05)
        car.add(node, plate(rounded([(-0.016, -0.010), (0.016, -0.010), (0.016, 0.010), (-0.016, 0.010)], 0.0095, True, 8), 0.004, 0.0014, mat=rod).at(frame(top + n * 0.0020, n, (0, -1, 0))), 0.05)
    end = upright(-w / 2 - 0.0085, v0)
    if end is not None:
        a, b = lay(np.array([[-w / 2 + 0.010, v0, 0.0], [-w / 2 - 0.0125, v0, 0.0]]))
        top, n = end
        car.add(node, pipe(np.array([a, (a + b) / 2, b]), 0.0033, 14, up=(0, 1, 0), ends="round", mat=rod), 0.05)
        low = min(b[2] - 0.0052, top[2] - 0.004)
        car.add(node, block(0.0085, 0.0150, top[2] - low + 0.003, 0.0032, 0.0014, mat=rod).at(frame((b[0] + s_ * 0.004, b[1], top[2] + 0.003), (0, 0, -1), (0, -1, 0))), 0.05)
    # The fine mesh over its outline.
    rim_ = plan(evenly(o, 0.004, True))
    def fine(p):
        d = np.full(len(p), 9.0)
        close = (p[:, 0] > rim_[:, 0].min() - 0.09) & (p[:, 0] < rim_[:, 0].max() + 0.09) & (p[:, 1] > rim_[:, 1].min() - 0.09) & (p[:, 1] < rim_[:, 1].max() + 0.09) & (p[:, 2] > car.eye[2])
        if close.any():
            d[close] = near(p[close][:, :2], rim_, True)[0]
        return np.interp(d, [0.0, 0.016, 0.075], [0.0042, 0.0060, 0.05])
    def shade(P):
        """The visor's own shadow on what it lies against: the daylight comes from below and ahead, and reaches a finger's breadth into the gap."""
        d = np.full(len(P), 9.0)
        close = np.flatnonzero(fine(P) < 0.03)
        if len(close):
            d[close] = np.where(inside(P[close][:, :2], rim_), 0.0, near(P[close][:, :2], rim_, True)[0])
        return 1 - 0.80 * np.exp(-(d / 0.0200) ** 1.4)
    for n in under:
        if n in car.nodes:
            fined = [g.split(fine) for g in car.nodes[n]["geo"]]
            car.nodes[n]["geo"] = [g.tint(shade(g.P)[:, None] * np.ones(3)) for g in fined]
    car.add(node, into_car(made), 0.05)


def seal(path, up=(0, 0, 1), r=0.0065, flange=0.010, closed=False, mat="C_Rubber"):
    """A door's or a window's rubber seal along a path: a round bulb on a flange (up: from the flange to the bulb; a direction, or one a point)."""
    a = np.radians(np.linspace(-60, 240, 15))
    s = np.vstack([np.stack([r * np.cos(a), r * np.sin(a)], 1), [(-r * 0.62, -r - flange), (r * 0.62, -r - flange)]])
    return sweep(path, s, up=up, closed=closed, step=0.012, mat=mat)


def boot(outline, top, height, folds=5, deep=0.004, lean=(0.0, 0.0), sides=96, seed=0, mat="C_Boot"):
    """A gear lever's or a handbrake's gaiter in face coordinates: from a closed outline on the console (z = 0) up to a round neck of radius `top` at `height`, falling in soft folds;
    lean: where the neck stands (x, y)."""
    o = evenly(np.asarray(outline, float), lengths(np.asarray(outline, float), True)[-1] / sides, True)
    n = len(o)
    a = np.arctan2(o[:, 1] - o[:, 1].mean(), o[:, 0] - o[:, 0].mean())
    neck = np.stack([np.cos(a), np.sin(a)], 1) * top + np.asarray(lean, float)
    rng = np.random.default_rng(seed)
    ph = rng.uniform(0, 6.283, 6)
    rows = []
    for t in np.linspace(0, 1, folds * 12 + 1):
        k = t ** 0.75
        base = o * (1 - k) + neck * k
        bulge = 0.5 - 0.5 * np.cos(2 * math.pi * (folds * t + 0.10 * np.sin(2 * a + ph[0]) + 0.07 * np.sin(5 * a + ph[1])))
        amp = deep * (1 - 0.45 * t) * (1 + 0.3 * np.sin(3 * a + ph[2] + 4 * t)) * min(1, t * 9) * min(1, (1 - t) * 9)
        r = base - (o.mean(0) * (1 - k) + np.asarray(lean, float) * k)
        rows.append(np.c_[base + unit(r) * (bulge * amp)[:, None], height * t - 0.35 * amp * bulge])
    return strip(np.array(rows)[:, ::-1], closed=True, mat=mat)


def _tree_of(points):
    from mathutils.kdtree import KDTree
    k = KDTree(len(points))
    for i, p in enumerate(points):
        k.insert(p, i)
    k.balance()
    return k


# === the car ============================================================================================================================================================
def add_surfaces(rows):
    """Adds rows to Import/Cabin/surfaces.json, under a lock: several makers write it."""
    path, held = os.path.join(CABIN, "surfaces.json"), os.path.join(CABIN, "surfaces.lock")
    for _ in range(600):
        try:
            os.mkdir(held)
            break
        except FileExistsError:
            try:
                if time.time() - os.path.getmtime(held) > 30:
                    os.rmdir(held)
            except OSError:
                pass
            time.sleep(0.1)
    try:
        table = json.load(open(path, encoding="utf-8"))
        table.update(rows)
        json.dump(table, open(path + ".new", "w", encoding="utf-8"), indent=1)
        os.replace(path + ".new", path)
    finally:
        os.rmdir(held)


def to_gltf(P):
    """Blender's axes to glTF's: (x, y forward, z up) -> (x, z, -y)."""
    P = np.asarray(P, float)
    return np.stack([P[..., 0], P[..., 2], -P[..., 1]], -1)


def from_gltf(P):
    P = np.asarray(P, float)
    return np.stack([P[..., 0], -P[..., 2], P[..., 1]], -1)


# Materials every car has without saying so (a maker may give any of them anew): name -> (surface, albedo, how).
USUAL = {
    "C_Plastic": ("plastic_fine", 0.042, {}), "C_Dark": ("plain", 0.030, {"rough": 0.85}), "C_Legend": ("plain", (0.72, 0.72, 0.70), {"rough": 0.55, "lit": (0.05, 0.05, 0.048)}),
    "C_Thread": ("thread", 0.045, {}), "C_Chrome": ("chrome", (0.62, 0.63, 0.65), {}), "C_Steel": ("metal_satin", (0.42, 0.42, 0.43), {}), "C_Rubber": ("rubber", 0.035, {}),
    "C_Needle": ("plain", (0.80, 0.10, 0.02), {"rough": 0.45, "lit": (0.30, 0.10, 0.05)}), "C_Live": ("plain", 0.04, {"rough": 0.4}),
}

# The dark skins and plastics: tile -> (its own mean roughness, what it shall come to, the strength of its sheen, how much deeper its grain). Satin, as the scans are, and with the engine's usual
# half of specular, the white sheen was two to three times the leather's own light: with the sun behind the driver a black dash stood there as an even pale grey board, brighter than the road (0.92).
# Matt they fall to charcoal, and the grain breaks what sheen is left. A light skin (tan leather, grey trim) shows its colour anyway and keeps its tile's.
# Matt alone they stood in the sun as one even grey, like clay, from the glass to the driver (0.93). Then: how much larger the tile is laid (a pixel of the seat's picture covers 1.1 mm of the lid, its
# grain has to be 2 to 3), the share of its colour a black skin's body goes without in the sun, and how strongly it mirrors the sky where it is seen flat (cars.py, CABIN_HLSL and CABIN_FILL_HLSL).
# That mirror must stay weak: at 1.0 the lids were as light as the asphalt beside them, and blue; at 0.38 with a specular of 0.30 still 109 to 118 of 255 where 85 to 100 look black in the sun.
# More than half of a lid's light by day is the engine's own dull reflection of the sky, so the specular counts as much as the sheen.
# A steering wheel is the one part that hands polish: near black, with a thin band of light along the top of its rim. As dull as the lids it was a ring of grey foam (0.93).
DULL = {"plastic_coarse": (0.56, 0.70, 0.20, 2.4, 1.35, 0.60, 0.20), "softskin": (0.63, 0.70, 0.20, 2.6, 1.5, 0.60, 0.20), "vinyl": (0.50, 0.70, 0.20, 2.4, 1.35, 0.60, 0.20),
        "leather_fine": (0.52, 0.70, 0.20, 2.6, 1.4, 0.60, 0.20), "leather_wheel": (0.46, 0.42, 0.50, 1.3, 1.0, 0.55, 1.30), "plastic_fine": (0.57, 0.64, 0.38, 1.0, 1.0, 0.40, 0.30)}
DARK = 0.08          # the brightest albedo that counts as dark


def start(key):
    """The car whose cabin is made: its old model as a reference (car.eye, car.wheel, car.dials, car.mirror_was, car.shell) and the new cabin's store."""
    return Cabin(key)


class Shell:
    """The old model's body as the new cabin must fit it (Blender's axes), without the triangles the car's drop rules take out. kind: glass, paint or other."""

    def __init__(self, tri, kind, node, material, names):
        self.tri, self.kind, self.node, self.material, self.names = tri, kind, node, material, names
        self.trees = {}

    def _bvh(self, what):
        if what not in self.trees:
            pick = np.arange(len(self.tri)) if what == "all" else np.flatnonzero(self.kind != "glass") if what == "body" else np.flatnonzero(self.kind == what)
            T = np.arange(len(pick) * 3).reshape(-1, 3)
            self.trees[what] = BVHTree.FromPolygons(self.tri[pick].reshape(-1, 3).tolist(), T.tolist()), pick
        return self.trees[what]

    def ray(self, origin, toward, what="all", direction=False):
        """The first thing of the old car from origin through a point (direction=True: along a direction): (distance, point, node's name, material) or None. what: all, glass, paint, other, body."""
        o = np.asarray(origin, float)
        d = unit(toward) if direction else unit(np.asarray(toward, float) - o)
        tree, pick = self._bvh(what)
        place, _, i, far = tree.ray_cast(Vector(o), Vector(d))
        return None if place is None else (far, np.array(place), self.names[self.node[pick[i]]], self.material[pick[i]])

    def nearest(self, point, what="all"):
        """The nearest place of the old car: (distance, point, node's name, material)."""
        tree, pick = self._bvh(what)
        place, _, i, far = tree.find_nearest(Vector(point))
        return None if place is None else (far, np.array(place), self.names[self.node[pick[i]]], self.material[pick[i]])

    def glass_over(self, x, y, z0=-0.5):
        """The height of the glass over a place of the plan (None: no glass there)."""
        hit = self.ray((x, y, z0), (0, 0, 1), "glass", True)
        return None if hit is None else float(hit[1][2])

    def lining(self, points, direction, gap=0.010, what="body", far=0.45, smooth=3, toward=None):
        """A Surface that lines the old body from inside: from a grid of points in the cabin (nu, nv, 3) rays go along a direction (one, or one a point); the skin stands `gap` in front of what
        they meet within `far`, gaps in the body bridged, bumps smoothed over. For roof linings, pillars, door tops, sills. It faces `toward` (a point; None: where the rays start)."""
        G = np.asarray(points, float)
        D = np.broadcast_to(unit(np.asarray(direction, float)), G.shape)
        tree, _ = self._bvh(what)
        d = np.full(G.shape[:2], np.nan)
        for i, j in np.ndindex(d.shape):
            hit = tree.ray_cast(Vector(G[i, j]), Vector(D[i, j]), far)
            d[i, j] = hit[3] if hit[0] is not None else np.nan
        if np.isnan(d).all():
            raise ValueError("no ray meets the body: turn the direction or start nearer")
        def around(x):
            p = np.pad(x, 1, mode="edge")
            return np.stack([p[:-2, 1:-1], p[2:, 1:-1], p[1:-1, :-2], p[1:-1, 2:]])
        real = d.copy()
        for _ in range(400):
            if not np.isnan(d).any():
                break
            n = around(d)
            count = (~np.isnan(n)).sum(0)
            d = np.where(np.isnan(d) & (count > 0), np.nansum(n, 0) / np.maximum(count, 1), d)
        for _ in range(smooth):
            d = 0.5 * d + 0.125 * around(d).sum(0)
        d = np.where(np.isnan(real), d, np.minimum(d, real))
        P = G + D * (d - gap)[..., None]
        s = Surface(P)
        uv = np.stack(np.meshgrid(np.linspace(0, s.U, 12), np.linspace(0, s.V, 12)), -1).reshape(-1, 2)
        at = s.at(uv)
        look = (np.asarray(toward, float) - at) if toward is not None else (G.reshape(-1, 3).mean(0) - at)
        return s if (unit(look) * s.normal(uv)).sum() >= 0 else Surface(P[:, ::-1])

    def side(self, y, z, right=False, what="body"):
        """How far out the door's inner side is at (y, z): x of the first body skin from the seat's middle outwards."""
        hit = self.ray((0.38 if right else -0.38, y, z), (1 if right else -1, 0, 0), what, True)
        return None if hit is None else float(hit[1][0])


class Cabin:
    def __init__(self, key):
        from prepare_car_model import load, world_matrices, subtree
        from prepare_model_car import read_accessor
        self.key, self.work = key, os.path.join(WORK, key)
        os.makedirs(self.work, exist_ok=True)
        bpy.ops.wm.read_factory_settings(use_empty=True)
        self.nodes, self.looks, self.scales, self.pictures, self.rules, self.seat_said = {}, {}, {}, {}, [], {}
        self.table = json.load(open(os.path.join(CABIN, "surfaces.json"), encoding="utf-8"))
        doc, blob = load(os.path.join(MODELS, f"{key}.glb"))
        worlds, parents = world_matrices(doc)
        names = [n.get("name", "") for n in doc["nodes"]]
        turn = np.array([[1, 0, 0, 0], [0, 0, -1, 0], [0, 1, 0, 0], [0, 0, 0, 1.0]])
        def place(name):
            if name not in names:
                return None
            m = turn @ worlds[names.index(name)]
            m[:3, :3] = m[:3, :3] / np.linalg.norm(m[:3, :3], axis=0)
            return m
        self.eye = place("Eye")[:3, 3]
        w = place("Steering")
        # The wheel's local y is the column's axis towards the driver; as a face frame: right, up, out.
        self.wheel = frame(w[:3, 3], w[:3, 1], (0, 0, 1)) if w is not None else None
        d = place("Dials")
        self.dials = frame(d[:3, 3], d[:3, 2], (0, 0, 1)) if d is not None else None
        m = place("Mirror") if "Mirror" in names else place("MirrorHung")
        self.mirror_was = frame(m[:3, 3], m[:3, 2], (0, 0, 1)) if m is not None else None
        tri, node, mat, tops = [], [], [], []
        root = names.index("CarModel")
        for i in subtree(doc, root):
            n = doc["nodes"][i]
            up = i
            chain = [names[i]]
            while parents.get(up) is not None and parents[up] != root:
                up = parents[up]
                chain.append(names[up])
            if "mesh" not in n or names[up] in ("Eye", "Dials", "Mirror", "MirrorHung") or any(c.startswith("Wheel") and c[5:].isdigit() for c in chain):
                continue
            for p in doc["meshes"][n["mesh"]]["primitives"]:
                P = read_accessor(doc, blob, p["attributes"]["POSITION"]) @ worlds[i][:3, :3].T + worlds[i][:3, 3]
                t = read_accessor(doc, blob, p["indices"]).astype(np.int64).reshape(-1, 3) if "indices" in p else np.arange(len(P)).reshape(-1, 3)
                tri.append(from_gltf(P)[t])
                node += [i] * len(t)
                mat += [doc["materials"][p["material"]].get("name", "") if "material" in p else ""] * len(t)
                tops += ["\n".join(chain)] * len(t)
        self._old = np.concatenate(tri), np.array(node), np.array(mat), np.array(tops)
        self._names, self._shell = names, None
        for name, (surface, albedo, how) in USUAL.items():
            self.material(name, surface, albedo, **how)
        self.looks_used = set()
        log(f"{key}: eye {self.eye.round(3).tolist()}, wheel's hub {None if self.wheel is None else self.wheel[:3, 3].round(3).tolist()}, dials {None if self.dials is None else self.dials[:3, 3].round(3).tolist()}")

    # --- the old model -------------------------------------------------------------------------------------------------------------------------------------------------
    def drop(self, node=None, material=None, low=None, high=None, keep_low=None, keep_high=None, cut=False):
        """Takes triangles out of the old model: by a pattern of their node's (or an ancestor's) name, of their material, and by a box (low, high in Blender's axes; the triangle's middle counts),
        not those in the keep box. cut: the box cuts through the triangles, for an edge that stays in sight. `python cars_join.py --list <key>` names them."""
        rule = {}
        if node:
            rule["node"] = node
        if material:
            rule["material"] = material
        turned = lambda a, b: [[float(a[0]), float(a[2]), float(-b[1])], [float(b[0]), float(b[2]), float(-a[1])]]
        if low is not None:
            rule["box"] = turned(low, high)
        if keep_low is not None:
            rule["keep_box"] = turned(keep_low, keep_high)
        if cut:
            rule["cut"] = True
        self.rules.append(rule)
        self._shell = None
        return self

    @property
    def shell(self):
        """What stays of the old model (Shell): ask it where the windscreen, the doors and the roof are."""
        if self._shell is None:
            import re
            tri, node, mat, tops = self._old
            mid = to_gltf(tri.mean(1))
            gone = np.zeros(len(tri), bool)
            for r in self.rules:
                hit = np.ones(len(tri), bool)
                for key, values in (("node", tops), ("material", mat)):
                    if key in r:
                        yes = {v: any(re.search(r[key], x) for x in str(v).split("\n")) for v in np.unique(values)}
                        hit &= np.array([yes[v] for v in values])
                for key, keep in (("box", True), ("keep_box", False)):
                    if key in r:
                        inbox = ((mid >= np.array(r[key][0])) & (mid <= np.array(r[key][1]))).all(1)
                        hit &= inbox if keep else ~inbox
                gone |= hit
            steering = np.array([str(t).split("\n")[-1] == "Steering" for t in tops])
            keep = ~gone & ~steering
            kind = np.where(np.char.startswith(mat.astype(str), "GLP_Glass"), "glass", np.where(np.char.startswith(mat.astype(str), "GLP_Paint"), "paint", "other"))
            self._shell = Shell(tri[keep], kind[keep], node[keep], mat[keep], self._names)
        return self._shell

    def slice(self, x=None, y=None, z=None, name=None, low=None, high=None, extra=None):
        """Draws a cut through the old car (paint red, glass blue, the rest grey, what the drop rules take out pale) and through what has been added so far (black), with a 10 cm grid, to
        <work>/slice_<name>.png. Give one of x, y, z; low, high: the picture's corners (2D: across, up)."""
        axis = 0 if x is not None else 1 if y is not None else 2
        value = (x, y, z)[axis]
        a, b = [(1, 2), (0, 2), (0, 1)][axis]
        def cut(tri):
            s = tri[..., axis] - value
            hit = (s.min(1) < 0) & (s.max(1) >= 0)
            t, s = tri[hit], s[hit]
            out = []
            for i in range(3):
                j = (i + 1) % 3
                c = (s[:, i] < 0) != (s[:, j] < 0)
                k = np.where(c, s[:, i] / np.where(c, s[:, i] - s[:, j], 1), np.nan)[:, None]
                out.append(np.where(c[:, None], t[:, i] + (t[:, j] - t[:, i]) * k, np.nan))
            q = np.stack(out, 1)
            order = np.argsort(np.isnan(q[..., 0]), axis=1, kind="stable")
            q = np.take_along_axis(q, order[..., None], 1)[:, :2]
            return q[..., [a, b]]
        shell = self.shell
        layers = [["#d8c8b8", cut(self._old[0])], ["#c02020", cut(shell.tri[shell.kind == "paint"])], ["#2050e0", cut(shell.tri[shell.kind == "glass"])], ["#808080", cut(shell.tri[shell.kind == "other"])]]
        for n, piece in self.nodes.items():
            g = Geo.join(piece["geo"])
            if len(g.T):
                P = g.P if piece["frame"] is None else g.P @ piece["frame"][:3, :3].T + piece["frame"][:3, 3]
                layers.append(["#000000", cut(P[g.T])])
        c = self.eye[[a, b]]
        low = np.array(low if low is not None else (c[0] - (0.5 if axis == 0 else 0.9), c[1] - 0.9 if axis < 2 else c[1] - 0.6))
        high = np.array(high if high is not None else (c[0] + (1.4 if axis == 0 else 1.3), c[1] + 0.4 if axis < 2 else c[1] + 1.3))
        said = {"plot": True, "out": os.path.join(self.work, f"slice_{name or 'xyz'[axis] + format(value, '+.2f')}.png"), "low": low.tolist(), "high": high.tolist(), "layers": [[c_, np.round(q[~np.isnan(q).any((1, 2))], 5).tolist()] for c_, q in layers],
                "marks": [[*self.eye[[a, b]].tolist(), "eye"]] + [[*np.asarray(p, float)[[a, b]].tolist(), w] for p, w in (extra or [])], "title": f"{self.key}: {'xyz'[axis]} = {value:g}, across {'xyz'[a]}, up {'xyz'[b]}"}
        job = os.path.join(self.work, "slice.json")
        json.dump(said, open(job, "w"))
        done = subprocess.run([shutil.which("python") or "python", os.path.join(HERE, "cabin_draw.py"), job], capture_output=True, text=True)
        log(done.stdout.strip() or done.stderr[-400:])
        return said["out"]

    # --- what the new cabin is made of ----------------------------------------------------------------------------------------------------------------------------------
    def material(self, name, surface="plain", albedo=0.04, rough=1.0, metal=None, fuzz=None, bump=None, lit=None, specular=None, lean=None, sheen=None, size=None, panes=None, ground=None):
        """Defines a material C_<What>: a row of surfaces.json, its albedo (one number or linear r, g, b: the colour it shall have; walnut, carbon and pictures: 1), and factors on the tile's
        roughness and relief. metal: 1 for the metal_* and chrome tiles (set by itself). lit: night glow (share of white, times the colour). specular: the sheen's strength as the engine counts it
        (0.5: any glossy plastic). A dark skin takes DULL's roughness, sheen and grain by itself, times the factors given here; one that gives its own specular is left as it is. lean: the share of its
        colour a black skin's body keeps from the sun (DULL's by itself). sheen: how strongly it mirrors the sky where it is seen flat (cars.py, CABIN_FILL_HLSL; DULL's by itself). size: how much larger
        than its own the tile is laid (a pixel of the seat's picture covers a millimetre of a pillar: its grain has to be 2 to 3 of them, or the trim looks airbrushed). panes: how far a satin metal shows the windows it mirrors in place of an even daylight (0 to 1; cars.py, CABIN_FILL_HLSL).
        ground: how light the plate of a lit drawn face is painted (linear): it does not shine with its print."""
        if not name.startswith("C_"):
            raise ValueError("materials are named C_<What>")
        if surface not in self.table:
            self.table = json.load(open(os.path.join(CABIN, "surfaces.json"), encoding="utf-8"))
        if surface not in self.table:
            raise ValueError(f"surfaces.json has no row {surface}; it has {sorted(self.table)}")
        a = np.broadcast_to(np.asarray(albedo, float), (3,)).copy()
        extras = {"surface": surface}
        if specular is None and surface in DULL and a.max() < DARK:
            own, wanted, specular, deeper, extras["size"], extras["lean"], extras["sheen"] = DULL[surface]
            rough, bump = min(rough, 1.04 if wanted > 0.65 else rough) * wanted / own, (1.0 if bump is None else bump) * deeper      # the makers had gone up to 1.10 against the same sheen
        if specular is not None:
            extras["specular"] = float(specular)
        if fuzz is not None:
            extras["fuzz"] = float(fuzz)
        for word, value in (("lean", lean), ("sheen", sheen), ("size", size), ("panes", panes), ("ground", ground)):
            if value is not None:
                extras[word] = float(value)
        if bump is not None:
            extras["bump"] = float(bump)
        if lit is not None:
            extras["lit"] = [float(v) for v in np.broadcast_to(np.asarray(lit, float), (3,))]
        self.looks[name] = {"albedo": a, "rough": float(rough), "metal": float(metal if metal is not None else surface.startswith(("metal", "chrome"))), "extras": extras}
        return name

    def add(self, node, geo, size=0.015, angle=42.0):
        """Puts Geo (in the car's frame) into a part: Cabin_Dash, Cabin_Console, Cabin_Door_L, Cabin_Door_R, Cabin_Seats, Cabin_Floor, Cabin_Roof, Cabin_Mirror, Body_<what> ... Several calls add
        up. size: the longest edge left in it (the occlusion's fineness: 0.03 for big plain skins such as a roof); angle: faces that meet at less are shaded round."""
        n = self.nodes.setdefault(node, {"geo": [], "frame": None, "size": size, "angle": angle, "moves": False})
        n["size"] = min(n["size"], size)
        n["geo"].append(geo)
        return self

    def _single(self, node, f, geo, moves, **kw):
        self.nodes[node] = {"geo": [geo], "frame": np.asarray(f, float), "size": 0.015, "angle": 42.0, "moves": moves, **kw}

    def steering(self, f, geo):
        """The steering wheel: f the hub's face frame (out: the column's axis towards the driver), geo in that frame's coordinates."""
        self._single("Steering", f, geo, True)

    def needle(self, gauge, f, geo, scale):
        """A needle: f its spindle's face frame (on the dial's face), geo from needle() (pointing straight up), scale [[value, degrees clockwise from up], ...] with rising values.
        Gauges: speed_kmh, speed_mph, rpm (thousands), water, oil_temp, oil_pressure, boost, volts, fuel (0 to 1), clock_hour, clock_minute."""
        self._single(f"Needle_{gauge}", f, geo, True)
        self.scales[gauge] = [[float(v), float(d)] for v, d in scale]

    def live(self, name, f, w, h, colour=""):
        """A picture the game draws: odo (7 : 1), trip (4 : 1), gear (1 : 1), speed, lcd (2 : 1), clock (3 : 1); f the face frame of its middle. colour: "", amber, red, green, blue, white, dark (on a
        reflecting display's grey-green); a clock takes those of the display it stands on (cars.py's CLOCKS)."""
        quad = Geo([(-w / 2, -h / 2, 0), (w / 2, -h / 2, 0), (w / 2, h / 2, 0), (-w / 2, h / 2, 0)], [(0, 1, 2), (0, 2, 3)], [(0, 1), (1, 1), (1, 0), (0, 0)], "C_Live").aged(0, 0)
        self._single(f"Live_{name}", f, quad, False, size=1.0)
        self.pictures[name] = colour

    def glass(self, f, outline):
        """The rear-view mirror's glass: f its middle's face frame, outline its own shape (2D, metres)."""
        o = np.asarray(outline, float)
        low, high = o.min(0), o.max(0)
        self._single("Mirror", f, sheet2(o, mat="GLP_MirrorGlass", uv=lambda p: np.stack([(p[:, 0] - low[0]) / (high[0] - low[0]), 1 - (p[:, 1] - low[1]) / (high[1] - low[1])], 1)).aged(0, 0), False, size=1.0)

    def on_glass(self, x, y, out=0.0, z0=0.1):
        """A place on the windscreen over (x, y) of the plan, `out` metres off its outside, and the glass's normal there. Beyond the pane's edge (a wiper's pivot stands on the scuttle) its last slope runs on."""
        over = lambda a, b: self.shell.glass_over(a, b, z0)
        back = 0.0
        while over(x, y - back) is None or over(x, y - back - 0.02) is None:
            back += 0.005
            if back > 0.25:
                raise ValueError(f"no windscreen near ({x:.3f}, {y:.3f})")
        y0 = y - back
        dy = (over(x, y0) - over(x, y0 - 0.02)) / 0.02
        side = [(a, over(x + a, y0)) for a in (-0.01, 0.01)]
        dx = (side[1][1] - side[0][1]) / 0.02 if None not in (side[0][1], side[1][1]) else 0.0
        n = unit((-dx, -dy, 1.0))
        return np.array([x, y, over(x, y0) + dy * back]) + n * out, n

    def wiper(self, a, b, pivot, knee, hook, mat="C_Small", rubber="C_Rubber"):
        """A wiper at rest on the windscreen, places (x, y) of the plan: the blade from a to b (the rubber on the glass, a long yoke with two small ones, the clip), the arm from its pivot over the
        knee to the hook, whence its rod reaches down to the blade's middle. Lay it as the car's own lies: from the seat it is seen across the foot of every picture."""
        a, b = np.asarray(a, float), np.asarray(b, float)
        t = np.linspace(0, 1, 40)
        line = [self.on_glass(*(a + (b - a) * q)) for q in t]
        P, n = np.array([q[0] for q in line]), line[20][1]
        made = sweep(P + n * 0.0050, np.array([(-0.0009, -0.0046), (0.0009, -0.0046), (0.0030, 0.0030), (0.0030, 0.0046), (-0.0030, 0.0046), (-0.0030, 0.0030)]), up=n, mat=rubber)
        def yoke(a, b, rise, w, h0):
            k = (t >= a) & (t <= b)
            u = (t[k] - a) / (b - a)
            q = P[k] + n * (h0 + rise * np.sin(np.pi * u) ** 0.7)[:, None]
            return sweep(q, box2(w, 0.0042, 0.0010), up=n, scale=np.stack([0.55 + 0.45 * np.sin(np.pi * u), np.ones(len(u))], 1), mat=mat)
        made += yoke(0.14, 0.86, 0.0150, 0.0110, 0.0125) + yoke(0.02, 0.30, 0.0060, 0.0080, 0.0098) + yoke(0.70, 0.98, 0.0060, 0.0080, 0.0098)
        mid = P[20] + n * 0.0290
        made += block(0.0240, 0.0110, 0.0080, 0.0030, 0.0015, mat=mat).at(frame(mid - n * 0.004, n, P[21] - P[19]) @ np.eye(4))
        a_, b_, c_ = self.on_glass(*pivot, 0.008)[0], self.on_glass(*knee, 0.024)[0], self.on_glass(*hook, 0.030)[0]
        thick = np.array([a_ + (b_ - a_) * q for q in np.linspace(0, 1, 10)])
        made += sweep(thick, box2(0.0170, 0.0090, 0.0025), up=n, scale=np.stack([np.linspace(1.15, 0.62, 10), np.linspace(1.2, 0.85, 10)], 1), mat=mat)
        rod = spline(np.array([b_ - (b_ - a_) * 0.04, b_ + (c_ - b_) * 0.45, c_, mid + (c_ - mid) * 0.45 + n * 0.004, mid]), 0.008)
        made += pipe(rod, 0.0029, 10, up=(1, 0, 0) if abs(unit(c_ - b_)[0]) < 0.6 else (0, 0, 1), ends="round", mat=mat)
        return made + lathe(bent([(0.0150, -0.020), (0.0150, 0.0060), (0.0100, 0.0110), (0.0, 0.0120)], 0.002, 4), 32, mat=mat).at(frame(a_, n, (0, 1, 0)))

    def seat(self, eye=None, fov=None, drop=None):
        """Moves the driver's eyes (a point of the car) or changes the seat's view (vertical field of view in degrees; how far under the eyes it aims 14 m ahead: 1.0)."""
        if eye is not None:
            self.eye = np.asarray(eye, float)
            self.seat_said["eye"] = True
        for k, v in (("fov", fov), ("drop", drop)):
            if v is not None:
                self.seat_said[k] = v

    # --- finishing ------------------------------------------------------------------------------------------------------------------------------------------------------
    def finish(self, occlusion=True, dust=1.0, wear=1.0, reach=0.09, floor=0.22, samples=6, check=True, to=None, windows=0.0, floors=None):
        """Cuts big triangles, makes the normals, bakes the occlusion (the old body stands round), lays dust and wear, writes parts/<key>.glb and .json and checks them.
        reach: how far round a point the occlusion looks (metres; Lumen does the rest); floor: the darkest it gets. occlusion=False: quick, for shapes. to (or to=<folder> on the command
        line): another folder than Import/Cars/parts (trials that shall not become the car's cabin). windows (0 to 1): how far the occlusion also counts what a point sees of the outside through the windows, for the
        daylight the material adds to a cabin (cars.py, CABIN_FILL_HLSL): footwells and undersides turn dark, what looks at the glass stays at 1. floors: {node: its own floor}, e.g. for a roof lined in
        a dark cloth, which the sunlit road and dash light from below."""
        t0 = time.time()
        self.to, self.floors = to or next((a[3:] for a in sys.argv if a.startswith("to=") and ("/" in a or "\\" in a)), None) or PARTS, floors or {}
        made = {}
        for name, n in self.nodes.items():
            g = Geo.join(n["geo"]).sound()
            if not len(g.T):
                continue
            g = g.split(n["size"])
            pick, T, N = g.normals(n["angle"])
            made[name] = {"P": g.P[pick], "UV": g.UV[pick], "C": g.C[pick], "A": g.A[pick], "N": N, "T": T, "M": g.M, "names": g.names, "frame": n["frame"], "moves": n["moves"]}
        t1 = time.time()
        log(f"{len(made)} nodes, {sum(len(m['T']) for m in made.values())} triangles, normals after {t1 - t0:.0f} s")
        self._bake(made, reach, samples if occlusion else 0, windows)
        t2 = time.time()
        self._age(made, dust, wear, floor, windows)
        path = self._write(made)
        log(f"occlusion {t2 - t1:.0f} s, ageing and writing {time.time() - t2:.0f} s -> {path} ({os.path.getsize(path) / 1e6:.0f} MB)")
        if check:
            self._check(made)
        return made

    def _world(self, m):
        f = m["frame"]
        return (m["P"], m["N"]) if f is None else (m["P"] @ f[:3, :3].T + f[:3, 3], m["N"] @ f[:3, :3].T)

    def _bake(self, made, reach, samples, windows=0.0):
        """Occlusion at every point (Cycles on the processor, no lock needed): O[:, 0] within `reach`, O[:, 1] close by (a sixth of it). What moves is baked by itself; the still parts do not
        know it. O[:, 2], when windows counts: the share of all directions in which the outside is seen."""
        for m in made.values():
            m["O"] = np.ones((len(m["P"]), 3))
        if not samples:
            return
        still = [n for n, m in made.items() if not m["moves"] and not n.startswith(("Live_", "Mirror"))]
        groups = ([still] if still else []) + [[n] for n, m in made.items() if m["moves"] and n == "Steering"]
        scene = bpy.context.scene
        scene.render.engine, scene.cycles.device, scene.cycles.samples = "CYCLES", "CPU", samples
        scene.cycles.use_adaptive_sampling = False
        scene.render.bake.margin = 0
        mat = bpy.data.materials.new("Occlusion")
        mat.use_nodes = True
        nt = mat.node_tree
        nt.nodes.clear()
        out, emit, mix = nt.nodes.new("ShaderNodeOutputMaterial"), nt.nodes.new("ShaderNodeEmission"), nt.nodes.new("ShaderNodeCombineColor")
        reaches = [reach, reach / 6] + ([1.8] if windows else [])
        for i, r in enumerate(reaches):
            ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
            ao.samples, ao.inputs["Distance"].default_value = 4 if i < 2 else 16, r
            nt.links.new(ao.outputs["AO"], mix.inputs[i])
        nt.links.new(mix.outputs[0], emit.inputs[0])
        nt.links.new(emit.outputs[0], out.inputs[0])
        # The old body round it, the glass left out.
        shell = self.shell
        tri = shell.tri[shell.kind != "glass"].reshape(-1, 3)
        close = (np.abs(tri.reshape(-1, 3, 3).mean(1) - self.eye) < (1.2, 2.2, 1.4)).all(1)
        tri = tri.reshape(-1, 3, 3)[close].reshape(-1, 3)
        body = _object("Shell", tri, np.arange(len(tri)).reshape(-1, 3))
        for group in groups:
            P = np.vstack([self._world(made[n])[0] for n in group])
            N = np.vstack([self._world(made[n])[1] for n in group])
            at = np.r_[0, np.cumsum([len(made[n]["P"]) for n in group])]
            T = np.vstack([made[n]["T"] + a for n, a in zip(group, at)])
            ob = _object("Bake", P, T, N)
            ob.data.materials.append(mat)
            body.hide_render = group == ["Steering"]
            layer = ob.data.color_attributes.new("O", "FLOAT_COLOR", "POINT")
            ob.data.color_attributes.active_color = layer
            bpy.context.view_layer.update()
            for o in bpy.context.view_layer.objects:
                o.select_set(o is ob)
            bpy.context.view_layer.objects.active = ob
            bpy.ops.object.bake(type="EMIT", target="VERTEX_COLORS")
            c = np.empty(len(P) * 4, np.float32)
            layer.data.foreach_get("color", c)
            c = c.reshape(-1, 4)[:, :len(reaches)].astype(float)
            # Half a step of smoothing along the mesh takes the grain out.
            e = np.vstack([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])
            total, count = np.zeros_like(c), np.zeros(len(P))
            for a, b in ((0, 1), (1, 0)):
                np.add.at(total, e[:, a], c[e[:, b]])
                np.add.at(count, e[:, a], 1)
            c = 0.6 * c + 0.4 * total / np.maximum(count, 1)[:, None]
            # Points at one place with nearly one normal are one point.
            w = _weld(np.round(P / 1e-5) * 1e-5 + np.round(N) * 0.01)
            s = np.stack([np.bincount(w, c[:, k]) for k in range(c.shape[1])], 1) / np.bincount(w)[:, None]
            c = s[w]
            for n, a, b in zip(group, at[:-1], at[1:]):
                made[n]["O"][:, :c.shape[1]] = c[a:b] if group != ["Steering"] else np.c_[c[a:b, :2], np.ones((b - a, c.shape[1] - 2))]
            bpy.data.objects.remove(ob)
        bpy.data.objects.remove(body)

    def _age(self, made, dust, wear, floor, windows=0.0):
        """Vertex colours: dust on what looks up and in the corners, edges rubbed, slow differences of tone; the alpha the occlusion. The film of dust is even: its clouds, a hand to a forearm wide, lay on
        the dash tops like smoke on felt (0.92). Only a nap (suede, velour, carpet) keeps them: brushed one way here and another there, it does look like that."""
        rng = np.random.default_rng(3)
        k = rng.normal(size=(9, 3)) * rng.uniform(12, 60, (9, 1))
        ph = rng.uniform(0, 6.283, 9)
        for name, m in made.items():
            P, N = self._world(m)
            T, n = m["T"], len(P)
            slow = np.cos(P @ k.T + ph).mean(1)
            # Convex or hollow: how the normals open along the edges, per 5 mm.
            e = np.vstack([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])
            d = P[e[:, 1]] - P[e[:, 0]]
            bend = ((N[e[:, 1]] - N[e[:, 0]]) * d).sum(1) / np.maximum((d * d).sum(1), 1e-10)
            curve = (np.bincount(e[:, 0], bend, n) + np.bincount(e[:, 1], bend, n)) / np.maximum(np.bincount(e[:, 0], minlength=n) + np.bincount(e[:, 1], minlength=n), 1)
            edge = np.clip(curve * 0.0015, 0, 1)
            up = np.clip(N[:, 2], 0, 1) ** 2
            close = 1 - m["O"][:, 1]
            albedo = np.stack([self.looks[x]["albedo"] if x in self.looks else np.ones(3) for x in m["names"]])
            naps = np.array([self.table.get(self.looks[x]["extras"]["surface"], {}).get("fuzz", 0.0) > 0.3 if x in self.looks else False for x in m["names"]])
            of = np.zeros(n, np.int64)
            of[T.ravel()] = np.repeat(m["M"], 3)
            a, nap = albedo[of], naps[of]
            film = np.where(nap, 0.35 + 0.65 * np.clip(slow * 1.5 + 0.5, 0, 1), 0.65)
            lies = dust * m["A"][:, 0] * (0.006 + 0.030 * up * film + 0.030 * close * np.clip(N[:, 2] + 0.5, 0, 1)) * (0 if m["moves"] else 1)
            rub = wear * m["A"][:, 1]
            C = m["C"] * (1 + np.where(nap, 0.05, 0.015) * slow)[:, None]
            C = C * (1 + rub[:, None] * 0.22 * edge[:, None])
            grey = np.array([0.34, 0.31, 0.27])
            C = C + lies[:, None] * (grey - a * C).clip(0) / np.maximum(a, 0.02)
            o = m["O"]
            out = 1 - windows * (1 - np.clip((o[:, 2] + 0.03) / 0.25, 0, 1))      # 1: a fifth of all directions open, what the light share of cars.py stands for; 0.03: what the walls throw back
            least = self.floors.get(name, floor)
            m["C"] = np.c_[C, least + (1 - least) * np.clip(0.55 * o[:, 0] + 0.45 * o[:, 1], 0, 1) * out]

    def _write(self, made):
        """parts/<key>.glb and .json."""
        os.makedirs(self.to, exist_ok=True)
        doc = {"asset": {"version": "2.0", "generator": "cabin_lib"}, "scene": 0, "scenes": [{"nodes": []}], "nodes": [], "meshes": [], "materials": [], "accessors": [], "bufferViews": [], "buffers": [{"byteLength": 0}]}
        blob, looks = bytearray(), {}
        used = sorted({n for m in made.values() for n in m["names"]})
        for name in used:
            if name not in self.looks and name != "GLP_MirrorGlass":
                raise ValueError(f"no material {name}: car.material(\"{name}\", surface, albedo) first")
        # Colours over 1 would be cut in the engine: a material's brightest goes into its tint.
        top = {}
        for m in made.values():
            for i, name in enumerate(m["names"]):
                p = np.unique(m["T"][m["M"] == i])
                if len(p):
                    top[name] = max(top.get(name, 0), float(np.percentile(m["C"][p, :3], 99.7)))
        for name in used:
            if name == "GLP_MirrorGlass":
                doc["materials"].append({"name": name, "pbrMetallicRoughness": {"baseColorFactor": [0.02, 0.02, 0.022, 1.0], "metallicFactor": 0.0, "roughnessFactor": 0.05}})
            else:
                k = self.looks[name]
                tint = k["albedo"] / self.table[k["extras"]["surface"]].get("mean", 1.0)
                top[name] = min(max(top.get(name, 1.0), 0.05), 1 / max(tint.max(), 1e-6))
                doc["materials"].append({"name": name, "pbrMetallicRoughness": {"baseColorFactor": [*(tint * top[name]).clip(0, 1).round(5).tolist(), 1.0], "metallicFactor": k["metal"], "roughnessFactor": k["rough"]}, "extras": k["extras"]})
            looks[name] = len(doc["materials"]) - 1
        def put(data, kind, component, target, bounds=False):
            blob.extend(b"\0" * (-len(blob) % 4))
            doc["bufferViews"].append({"buffer": 0, "byteOffset": len(blob), "byteLength": data.nbytes, "target": target})
            blob.extend(data.tobytes())
            a = {"bufferView": len(doc["bufferViews"]) - 1, "componentType": component, "count": len(data), "type": kind}
            if bounds:
                a["min"], a["max"] = data.min(0).tolist(), data.max(0).tolist()
            doc["accessors"].append(a)
            return len(doc["accessors"]) - 1
        for name, m in sorted(made.items()):
            # A part in the car's frame turns to glTF's axes. Needles, live pictures and the mirror keep their face coordinates (x right, y up, z out) under a node with their frame; the
            # wheel's node wants y out of its face: (x, y, z) -> (x, z, -y).
            P, N, node = m["P"], m["N"], {"name": name}
            f = m["frame"]
            if f is None:
                P, N = to_gltf(P), to_gltf(N)
            else:
                R = to_gltf(f[:3, :3].T).T
                if name == "Steering":
                    P, N = np.stack([P[:, 0], P[:, 2], -P[:, 1]], 1), np.stack([N[:, 0], N[:, 2], -N[:, 1]], 1)
                    R = np.stack([R[:, 0], R[:, 2], -R[:, 1]], 1)
                M = np.eye(4)
                M[:3, :3], M[:3, 3] = R, to_gltf(f[:3, 3])
                node["matrix"] = M.T.ravel().round(9).tolist()
            primitives = []
            for i, look in enumerate(m["names"]):
                t = m["T"][m["M"] == i]
                if not len(t):
                    continue
                used_, t = np.unique(t, return_inverse=True)
                C = m["C"][used_].copy()
                C[:, :3] = (C[:, :3] / (top.get(look, 1.0) if look != "GLP_MirrorGlass" else 1.0)).clip(0, 1)
                # Body_ parts join the body's own mesh, which has no vertex colours: one part with them there makes the importer give all the others red ones.
                shade = {} if name.startswith("Body_") else {"COLOR_0": put(C.astype(np.float32), "VEC4", 5126, 34962)}
                primitives.append({"attributes": {"POSITION": put(P[used_].astype(np.float32), "VEC3", 5126, 34962, True), "NORMAL": put(unit(N[used_]).astype(np.float32), "VEC3", 5126, 34962),
                                                  "TEXCOORD_0": put(m["UV"][used_].astype(np.float32), "VEC2", 5126, 34962), **shade},
                                   "indices": put(t.astype(np.uint32).reshape(-1, 1), "SCALAR", 5125, 34963), "material": looks[look]})
            doc["meshes"].append({"name": name, "primitives": primitives})
            node["mesh"] = len(doc["meshes"]) - 1
            doc["nodes"].append(node)
            doc["scenes"][0]["nodes"].append(len(doc["nodes"]) - 1)
        if self.seat_said.get("eye"):
            doc["nodes"].append({"name": "Eye", "translation": to_gltf(self.eye).tolist()})
            doc["scenes"][0]["nodes"].append(len(doc["nodes"]) - 1)
        blob.extend(b"\0" * (-len(blob) % 4))
        doc["buffers"][0]["byteLength"] = len(blob)
        head = json.dumps(doc, separators=(",", ":")).encode()
        head += b" " * (-len(head) % 4)
        path = os.path.join(self.to, f"{self.key}.glb")
        with open(path + ".new", "wb") as file:
            file.write(struct.pack("<4sII", b"glTF", 2, 12 + 8 + len(head) + 8 + len(blob)) + struct.pack("<I4s", len(head), b"JSON") + head + struct.pack("<I4s", len(blob), b"BIN\0") + blob)
        os.replace(path + ".new", path)
        said = {"drop": self.rules, "needles": self.scales, "live": self.pictures}
        seat = ";".join(f"{k}={self.seat_said[k]:g}" for k in ("fov", "drop") if k in self.seat_said)
        if seat:
            said["seat"] = seat
        json.dump(said, open(os.path.join(self.to, f"{self.key}.json"), "w", encoding="utf-8"), indent=1)
        self._looks_written = len(looks)
        return path

    def _check(self, made):
        """What a maker must know before the engine tells him."""
        bad = []
        total = 0
        for name, m in sorted(made.items()):
            P, N, T = m["P"], m["N"], m["T"]
            total += len(T)
            log(f"  {name:22} {len(T):7} triangles, {len(P):7} points, {', '.join(m['names'])}")
            if len(T) > 350000:
                bad.append(f"{name} has {len(T)} triangles (350 000 a part at most)")
            f = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])
            against = ((f * N[T].sum(1)).sum(1) < 0).sum()
            if against:
                bad.append(f"{name}: {against} triangles with normals against their winding")
            a = np.linalg.norm(f, axis=1)
            q = m["UV"][T]
            b = np.abs((q[:, 1, 0] - q[:, 0, 0]) * (q[:, 2, 1] - q[:, 0, 1]) - (q[:, 2, 0] - q[:, 0, 0]) * (q[:, 1, 1] - q[:, 0, 1]))
            for i, look in enumerate(m["names"]):
                row = self.table.get(self.looks[look]["extras"]["surface"], {}) if look in self.looks else {}
                if not row.get("normal"):
                    continue
                s = m["M"] == i
                if a[s].sum() < 1e-5:
                    continue
                k = np.sqrt(b[s] / np.maximum(a[s], 1e-15))
                order = np.argsort(k)
                w = np.cumsum(a[s][order]) / a[s].sum()
                lo, mid, hi = (k[order][np.searchsorted(w, x)] for x in (0.05, 0.5, 0.95))
                if not 0.7 < mid < 1.45 or lo < 0.3 or hi > 3:
                    bad.append(f"{name}, {look}: texture scale {mid:.2f} (5 % under {lo:.2f}, 5 % over {hi:.2f}; 1 = metres)")
        if total > 900000:
            bad.append(f"{total} triangles (900 000 a car at most)")
        if self._looks_written > 26:
            bad.append(f"{self._looks_written} materials (about 25 a car)")
        for name in made:
            if not name.startswith(("Cabin_", "Needle_", "Live_", "Body_")) and name not in ("Steering", "Mirror"):
                bad.append(f"the game does not know a top node {name}")
        for g in self.scales:
            if g not in ("speed_kmh", "speed_mph", "rpm", "water", "oil_temp", "oil_pressure", "boost", "volts", "fuel", "clock_hour", "clock_minute"):
                bad.append(f"the game does not know the gauge {g}")
            if any(b[0] <= a[0] for a, b in zip(self.scales[g], self.scales[g][1:])):
                bad.append(f"{g}: the scale's values must rise")
        bad += self._outside(made) + self._backs(made)
        log(f"{self.key}: {total} triangles, {self._looks_written} materials; " + ("sound" if not bad else f"{len(bad)} thing(s) to look at:"))
        for b in bad:
            log("  !", b)

    def _backs(self, made):
        """Skins that show their back to the driver or the passenger: the engine draws nothing there."""
        parts = [(n, m) for n, m in made.items() if not n.startswith(("Live_", "Needle_", "Body_"))]
        if not parts:
            return []
        P, T, of = [], [], []
        k = 0
        for i, (n, m) in enumerate(parts):
            w = self._world(m)[0]
            P.append(w)
            T.append(m["T"] + k)
            of.append(m["M"] + i * 1000)
            k += len(w)
        P, T, of = np.vstack(P), np.vstack(T), np.concatenate(of)
        tree = BVHTree.FromPolygons(P.tolist(), T.tolist())
        a, b, c = (P[T[:, j]] for j in range(3))
        f = np.cross(b - a, c - a)
        size, middle = np.linalg.norm(f, axis=1), (a + b + c) / 3
        rng, seen, wrong, where = np.random.default_rng(4), {}, {}, {}
        for eye in (self.eye, self.eye * (-1, 1, 1), self.eye + (0, 0.05, 0.08)):
            for t in rng.choice(len(T), 5000, p=size / size.sum()):
                way = middle[t] - eye
                place, n, i, _ = tree.ray_cast(Vector(eye), Vector(unit(way)))
                if place is None:
                    continue
                seen[of[i]] = seen.get(of[i], 0) + 1
                if f[i] @ way > 0:
                    wrong[of[i]] = wrong.get(of[i], 0) + 1
                    where[of[i]] = middle[i]
        out = []
        for k, n in wrong.items():
            if n > max(4, 0.02 * seen[k]) and parts[k // 1000][0] != "Mirror":
                name, m = parts[k // 1000]
                out.append(f"{name}, {m['names'][k % 1000]}: {100 * n / seen[k]:.0f} % of what one sees of it from the seats is its back (not drawn by the engine), e.g. at {np.round(where[k], 3).tolist()}: flip() it, or close it")
        return out

    def _outside(self, made, tolerance=0.004):
        """Points of the still parts that the car's own glass or paint hides from the driver: they stand through the windscreen or the body."""
        out = []
        tree, pick = self.shell._bvh("all")
        kind = self.shell.kind[pick]
        rng = np.random.default_rng(1)
        for name, m in made.items():
            if m["frame"] is not None or not name.startswith("Cabin_"):
                continue
            P = m["P"]
            P = P[rng.choice(len(P), min(len(P), 6000), replace=False)]
            through, deepest = {"glass": 0, "paint": 0}, {"glass": (0, None), "paint": (0, None)}
            for p in P:
                way = p - self.eye
                far = np.linalg.norm(way)
                o, left = self.eye.copy(), far
                place, _, i, d = tree.ray_cast(Vector(o), Vector(way / far), far - tolerance)
                if place is not None and kind[i] in through:
                    through[kind[i]] += 1
                    if far - d > deepest[kind[i]][0]:
                        deepest[kind[i]] = (far - d, p)
            for k, n in through.items():
                if n > len(P) * 0.002:
                    d, p = deepest[k]
                    out.append(f"{name}: {100 * n / len(P):.1f} % of its points stand behind the car's own {k}, up to {d * 1000:.0f} mm, e.g. at {np.round(p, 3).tolist()}")
        return out

    def sees(self, targets, blockers=("Steering",), extra=()):
        """How much of each target the driver sees past the wheel and the dash: targets {name: (frame, radius)}; prints and returns the shares."""
        tri = []
        for n, piece in self.nodes.items():
            if n.startswith(("Needle_", "Live_")):
                continue
            g = Geo.join(piece["geo"])
            P = g.P if piece["frame"] is None else g.P @ piece["frame"][:3, :3].T + piece["frame"][:3, 3]
            tri.append(P[g.T].reshape(-1, 3))
        P = np.vstack(tri)
        tree = BVHTree.FromPolygons(P.tolist(), np.arange(len(P)).reshape(-1, 3).tolist())
        shares = {}
        for name, (f, r) in targets.items():
            q = np.vstack([[0, 0]] + [circle(r * k, 24) for k in (0.35, 0.7, 0.98)])
            seen = 0
            for x, y in q:
                p = f[:3, 3] + f[:3, 0] * x + f[:3, 1] * y + f[:3, 2] * 0.002
                way = p - self.eye
                far = np.linalg.norm(way)
                seen += tree.ray_cast(Vector(self.eye), Vector(way / far), far - 0.004)[0] is None
            shares[name] = seen / len(q)
        log("the driver sees: " + ", ".join(f"{n} {100 * s:.0f} %" for n, s in shares.items()))
        return shares


def _object(name, P, T, N=None):
    """A Blender object from arrays."""
    me = bpy.data.meshes.new(name)
    me.vertices.add(len(P))
    me.vertices.foreach_set("co", np.asarray(P, np.float32).ravel())
    me.loops.add(len(T) * 3)
    me.loops.foreach_set("vertex_index", np.asarray(T, np.int32).ravel())
    me.polygons.add(len(T))
    me.polygons.foreach_set("loop_start", np.arange(0, len(T) * 3, 3, dtype=np.int32))
    me.polygons.foreach_set("use_smooth", np.ones(len(T), bool))
    me.update()
    if N is not None:
        me.normals_split_custom_set_from_vertices(np.asarray(N, np.float32).tolist())
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob
