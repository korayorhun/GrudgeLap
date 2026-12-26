"""The last step before Cabin.finish(): nothing of the cabin stands outside the car's painted skin. Where a trim came through the paint it lay on the car as a light line or a dark flake for everybody
who looks at it from outside (0.93: the corner plates of the 458 and the McLaren, the Golf's side trims and the border of its rear window, the corners of the 205's roof lining).

    from cabin_tuck import clear_of_arch, tuck
    tuck(car)               # points outside the paint, or nearer under it than `under`, go back under it
    clear_of_arch(car)      # doors and their dark sheets end before the front wheel arch

A point is outside when it sees the sky away from the paint's place nearest to it. Only points that nobody in the seat can see are moved (they lay behind the paint), so the view from
the seat stays as it was. What lies in an opening, nearest to a panel's free edge, is a seal and stays; so do rubber and thread."""
import re

import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from cabin_lib import log


def _welded(tri):
    points, index = np.unique(np.round(tri.reshape(-1, 3), 5), axis=0, return_inverse=True)
    return points, index.reshape(-1, 3)


def _free_edges(faces):
    """Which edges of each triangle belong to it alone (n, 3)."""
    edges = np.sort(np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]]), axis=1)
    _, inverse, count = np.unique(edges, axis=0, return_inverse=True, return_counts=True)
    return (count[inverse.ravel()] == 1).reshape(3, -1).T


def _to_edge(points, face, free, place):
    """How far a place on a triangle lies from the triangle's free edges."""
    far = np.inf
    for k in np.flatnonzero(free):
        a, b = points[face[k]], points[face[(k + 1) % 3]]
        way = b - a
        t = np.clip((place - a) @ way / max(way @ way, 1e-15), 0.0, 1.0)
        far = min(far, float(np.linalg.norm(place - a - t * way)))
    return far


_AROUND = np.array([(np.cos(k * 2.399963) * np.sqrt(1 - h * h), np.sin(k * 2.399963) * np.sqrt(1 - h * h), h) for k, h in enumerate(np.linspace(-0.98, 0.98, 60))])          # 60 ways, evenly round a ball


def _in(points, box):
    return ((points >= np.array(box[0])) & (points <= np.array(box[1]))).all(1)


def _pieces(car, nodes, leave=()):
    """(the node's name, its list of pieces, a piece's index in it, which of the piece's points may be moved) for the cabin's fixed parts."""
    for name, entry in car.nodes.items():
        if not re.match(nodes, name) or entry["frame"] is not None:
            continue
        for i, geo in enumerate(entry["geo"]):
            if not len(geo.T):
                continue
            held = np.array([n in leave for n in geo.names])[geo.M]
            free = np.zeros(len(geo.P), bool)
            free[geo.T[~held].ravel()] = True
            yield name, entry["geo"], i, free


def _facing(geo):
    """The way each point's faces look (not of length 1)."""
    t = geo.P[geo.T]
    n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    out = np.zeros_like(geo.P)
    for k in range(3):
        np.add.at(out, geo.T[:, k], n)
    return out


def tuck(car, nodes="Cabin_", leave=("C_Rubber", "C_Thread", "C_Frit"), but=(), only=None, more=None, under=0.0012, apart=0.0006, reach=0.045, edge=0.001):
    """nodes: which parts (a pattern); leave: materials that stay as they are; but: boxes ((x, y, z), (x, y, z)) whose points stay, for what is meant to lie outside, a wiper; only: boxes outside of
    which nothing is moved; more: a pattern of further materials of the old model that count as its skin; apart: how much deeper than `under` a face goes that looks into the cabin, so that the two sides
    of a double sheet do not fall together; reach: how far outside a point may stand and still be taken back; edge: nearer than this to a panel's free edge a point is in an opening."""
    shell = car.shell
    coat = shell.kind == "paint"
    if more:
        coat = coat | np.array([bool(re.search(more, m)) for m in shell.material.astype(str)])
    points, faces = _welded(shell.tri[coat])
    free_edges, skin = _free_edges(faces), BVHTree.FromPolygons(points.tolist(), faces.tolist(), all_triangles=True)
    everything, _ = shell._bvh("all")
    foot = shell.tri.reshape(-1, 3).min(0), shell.tri.reshape(-1, 3).max(0)

    def leads_out(place, d):
        """Whether nothing of the car lies that way. Two rays: a single one slips through the seam between the halves of a mirrored body."""
        return all(everything.ray_cast(Vector(place), Vector(d + np.array(turn)), 8.0)[0] is None for turn in ((0.0, 0.0, 0.0), (0.011, 0.007, 0.0)))

    def open_sky(place, way):
        """Whether a ray from the place leaves the car, not through its open bottom: there it ends on the road under the car, where nobody stands."""
        for lean in ((0.0, 0.0, 0.0), (0.0, 0.0, 0.35), (0.0, 0.35, 0.0), (0.0, -0.35, 0.0)):
            d = way + np.array(lean)
            if leads_out(place + way * 3e-4, d):
                ends = place + d * ((foot[0][2] - 0.12 - place[2]) / d[2]) if d[2] < -1e-6 else foot[1] + 1.0
                if not ((ends[:2] > foot[0][:2]) & (ends[:2] < foot[1][:2])).all():
                    return True
        return False

    def sky(place, way):
        """How many of the ways round `way` lead out of the car."""
        return sum(leads_out(place + way * 3e-4, d) for d in _AROUND if d @ way > 0.2 and d[2] > -0.2)

    def over(point, near):
        """(how far a point stands out of the skin, less than 0: under it; the way out there), or None: no outer skin within `near`, or the point lies in an opening."""
        place, _, j, far = skin.find_nearest(Vector(point), near)
        if place is None or free_edges[j].any() and _to_edge(points, faces[j], free_edges[j], np.array(place)) < edge:
            return None
        q = np.array(place)
        if far > 1e-6:
            way = (point - q) / far
        else:
            a, b, c = points[faces[j]]
            way = np.cross(b - a, c - a)
            way = way / max(np.linalg.norm(way), 1e-15)
        if open_sky(point, way):                                              # from the point, not from the paint: what something else hides from outside may stay
            if not open_sky(q, -way) or sky(point, way) > sky(q, -way):       # an empty old model lets the sky in from its inner side too: then the side with more of it is the outer one
                return far, way
        return (-far, -way) if far < 0.012 and open_sky(q, -way) else None

    told = {}
    for name, pieces, i, free in _pieces(car, nodes, leave):
        geo = pieces[i]
        for box in but:
            free &= ~_in(geo.P, box)
        if only is not None:
            free &= np.any([_in(geo.P, box) for box in only], 0)
        new, look, close = geo.P.copy(), None, np.zeros(len(geo.P), bool)
        for k in np.flatnonzero(free):
            stands = over(geo.P[k], reach)
            if stands is None:
                continue
            high, way = stands
            close[k] = True
            look = _facing(geo) if look is None else look
            deep = under + (apart if look[k] @ way < 0 else 0.0)
            if high > -deep:
                new[k] -= way * (high + deep)
            if high > 1e-6:
                said = told.setdefault(name, [0, 0.0, geo.P[k].copy(), geo.P[k].copy()])
                said[0], said[1], said[2], said[3] = said[0] + 1, max(said[1], high), np.minimum(said[2], geo.P[k]), np.maximum(said[3], geo.P[k])
        # Between its corners a wide triangle may still come out of a hollow in the skin: then its corners go deeper.
        near, first = geo.T[close[geo.T].any(1)], new.copy()
        for _ in range(4):
            deeper = np.zeros(len(new))
            way_ = np.zeros_like(new)
            for t in near:
                p = new[t]
                for m in (p.mean(0), (p[0] + p[1]) / 2, (p[1] + p[2]) / 2, (p[2] + p[0]) / 2):
                    stands = over(m, 0.012)
                    if stands is not None and stands[0] > -0.0004:
                        k = t[free[t] & (deeper[t] < stands[0] + 0.0008)]
                        deeper[k], way_[k] = stands[0] + 0.0008, stands[1]
            if not deeper.any():
                break
            last = new.copy()
            new -= way_ * deeper[:, None]
            for k in np.flatnonzero(deeper):                                  # between two panels a push out of the one may lead through the other
                stands = over(new[k], 0.012)
                if stands is not None and stands[0] > 0 or np.linalg.norm(new[k] - first[k]) > 0.006:
                    new[k] = last[k]
        if close.any():
            pieces[i] = geo.like(P=new)
    for name, (count, worst, a, b) in told.items():
        log(f"{name}: {count} points stood up to {worst * 1000:.1f} mm outside the paint at {a.round(3).tolist()} .. {b.round(3).tolist()}, now {under * 1000:.1f} mm under it")


def behind_glass(car, nodes, only, leave=("C_Rubber", "C_Thread", "C_Frit"), under=0.0030, reach=0.010, beside=0.007):
    """The points of a trim that came out through a pane, or lie nearer behind it than `under`, go back behind it: `under` is deeper than the glass's black border, which then hides them from outside.
    only: the boxes ((x, y, z), (x, y, z)) in which this is done; beside: how far past the pane's edge its plane still counts, for there a trim's lip crosses the gap between glass and paint."""
    points, faces = _welded(car.shell.tri[car.shell.kind == "glass"])
    pane = BVHTree.FromPolygons(points.tolist(), faces.tolist(), all_triangles=True)
    for name, pieces, i, free in _pieces(car, nodes, leave):
        geo = pieces[i]
        new, worst, count = geo.P.copy(), 0.0, 0
        for k in np.flatnonzero(free & np.any([_in(geo.P, box) for box in only], 0)):
            place, _, j, far = pane.find_nearest(Vector(geo.P[k]), reach)
            if place is None:
                continue
            q, (a, b, c) = np.array(place), points[faces[j]]
            out = np.cross(b - a, c - a)
            out = out / max(np.linalg.norm(out), 1e-15) * (1.0 if np.cross(b - a, c - a) @ (q - car.eye) > 0 else -1.0)
            high = float((geo.P[k] - q) @ out)
            if high > -under and np.linalg.norm(geo.P[k] - q - out * high) < beside:
                new[k] = geo.P[k] - out * (high + under)
                worst, count = max(worst, high), count + (high > 0)
        if (new != geo.P).any():
            pieces[i] = geo.like(P=new)
            log(f"{name}: {count} points stood up to {worst * 1000:.1f} mm before the glass, now {under * 1000:.1f} mm behind it")


def clear_of_arch(car, nodes="Cabin_(Door|Shade)", low=(0.58, 0.80, -0.60), high=(1.00, 1.30, 0.13), start=0.70, gap=0.006):
    """Doors and their dark sheets end `gap` before the front wheel arch: what lies in the box (x counts from the middle to both sides) is pressed together towards the box's rear end until it stands before
    the first wall of the body ahead of y = start."""
    body, pick = car.shell._bvh("body")
    side = lambda P: np.c_[np.abs(P[:, 0]), P[:, 1:]]
    front, walls = {}, {}
    for name, pieces, i, _ in _pieces(car, nodes):
        k = _in(side(pieces[i].P), (low, high))
        front[name] = max(front.get(name, low[1]), float(pieces[i].P[k, 1].max(initial=low[1])))
    for name, pieces, i, _ in _pieces(car, nodes):
        geo = pieces[i]
        new = geo.P.copy()
        for k in np.flatnonzero(_in(side(geo.P), (low, high))):
            hit = body.ray_cast(Vector((geo.P[k, 0], start, geo.P[k, 2])), Vector((0.0, 1.0, 0.0)), 0.6)
            if hit[0] is None or hit[0][1] - gap >= front[name]:
                continue
            end = max(hit[0][1] - gap, low[1] + 0.01)
            new[k, 1] = low[1] + (geo.P[k, 1] - low[1]) * (end - low[1]) / (front[name] - low[1])
            wall = f"{car.shell.names[car.shell.node[pick[hit[2]]]]} | {car.shell.material[pick[hit[2]]]}"
            said = walls.setdefault((name, wall), [0, 0.0])
            said[0], said[1] = said[0] + 1, max(said[1], float(geo.P[k, 1] - new[k, 1]))
        pieces[i] = geo.like(P=new)
    for (name, wall), (count, worst) in walls.items():
        log(f"{name}: {count} points drawn back by up to {worst * 1000:.0f} mm before {wall}")
