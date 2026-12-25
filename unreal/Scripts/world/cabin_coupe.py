"""What the two mid-engined coupes' cabins (cabin_v8.py, cabin_458.py) have in common: trims that line the old body from inside (pillars and roof rails, header, roof, the windscreen's black
border, door cards' ground, floor, bulkhead), an eye-shaped round vent, belts. Everything is measured from the car's own shell, so that it fits. Uses cabin_lib only."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cabin_lib import *  # noqa: E402,F403
from mathutils import Vector  # noqa: E402
from mathutils.bvhtree import BVHTree  # noqa: E402


def sewn(geo, surface, curve, pitch=0.0048, length=0.0036, thread=0.0006, double=0.0, closed=False, seed=0, lean=6.0, mat="C_Thread", sink=0.35):
    """The library's stitches(), but laid on the finished mesh `geo` of a skin instead of on the exact surface: a panel's flat triangles cut the corners of a bent skin, and thread that follows the
    exact surface drowns in them here and comes up there, which looks like stray scraps of thread."""
    tree = BVHTree.FromPolygons(geo.P.tolist(), geo.T.tolist())
    out, c = [], evenly(curve, 0.0015, closed)
    for r, off in enumerate([0.0] if not double else [-double / 2, double / 2]):
        way = unit(np.roll(c, -1, 0) - np.roll(c, 1, 0)) if closed else unit(np.gradient(c, axis=0))
        q = c + off * np.stack([-way[:, 1], way[:, 0]], 1)
        q = np.vstack([q, q[:1]]) if closed else q
        P, N = np.array(surface.at(q)), surface.normal(q)
        for i in range(len(P)):
            at, _, _, _ = tree.ray_cast(Vector(P[i] + N[i] * 0.008), Vector(-N[i]), 0.020)
            if at is not None:
                P[i] = at
        out.append(thread_along(P, N, pitch, length, thread, lean, seed + r, 1, mat, sink))
    return Geo.join(out)


def carve(geo, ducts, fine=0.0065):
    """A skin without what would stand in the air vents' ducts: ducts are (frame, outline), everything behind the outline goes. The rough edge lies behind the ducts' own dark walls."""
    for f, o in ducts:
        q = into(f, geo.P)[geo.T]
        c = q.mean(1)
        near = (np.abs(c[:, :2] - o.mean(0)) < np.ptp(o, 0) / 2 + 0.014).all(1) & (c[:, 2] < 0.004) & (c[:, 2] > -0.20)
        if not near.any():
            continue
        part = lambda k: Geo(geo.P, geo.T[k], geo.UV, C=geo.C, A=geo.A, M=geo.M[k], names=geo.names)
        close = part(near).split(fine)
        m = into(f, close.P[close.T].mean(1))
        gone = inside(m[:, :2], o) & (m[:, 2] < 0.004)
        if gone.any():
            close = Geo(close.P, close.T[~gone], close.UV, C=close.C, A=close.A, M=close.M[~gone], names=close.names)
            geo = part(~near) + close
    return geo


def shade(skin, deep=0.004, step=0.03, mat="C_Trim"):
    """A trim's other side, looking out: the engine's sun passes through faces that look away from it, so a trim that only looks into the cabin lets thin lines of sun through every shut line of
    the body above it."""
    behind = skin.lifted(Lift(lambda uv: np.full(len(uv), -deep)))
    return behind.sheet(step, mat, u=skin.rows(0, step * 2, 24.0), v=skin.rows(1, step, 18.0)).flip()


def glassy(hit):
    return hit is not None and hit[3].startswith("GLP_Glass")


class Frame:
    """The body's openings on the left side, scanned from inside: at stations along y the side window's upper edge S, the windscreen's (or roof's) edge W, the belt B, all as (x, z)."""

    def __init__(self, car, stations, middle=(-0.30, 0.12), rail=0.078):
        self.car, self.y = car, np.asarray(stations, float)
        S, W, G, B = [], [], [], []
        for y in self.y:
            c = np.array([middle[0], y, middle[1]])
            run = []
            for a in np.arange(-2, 92, 0.25):
                h = car.shell.ray(c, (-math.cos(math.radians(a)), 0, math.sin(math.radians(a))), "all", True)
                run.append((a, None if h is None else ("g" if glassy(h) else "b"), None if h is None else h[1][[0, 2]]))
            kinds = "".join(k or "." for _, k, _ in run)
            pts = [p for _, _, p in run]
            # From straight up downwards: the windscreen's glass (if there), the pillar, the side window, the belt.
            i = len(run) - 1
            ahead = kinds[i] == "g"
            if ahead:
                while i > 0 and kinds[i] == "g":
                    i -= 1
                W.append(pts[i] if pts[i] is not None else pts[i + 1])
                G.append(pts[i + 1])
            j = i
            if ahead:
                while j > 0 and kinds[j] != "g":
                    j -= 1
                j = j + 1 if kinds[j] == "g" else None
            else:                                                         # under the roof: from the belt up over the side glass to its end (further up may stand the windscreen)
                k = 0
                while k < len(run) and not (kinds[k] == "g" and pts[k][0] < -0.5):
                    k += 1
                while k < len(run) and kinds[k] == "g":
                    k += 1
                j = k if k < len(run) else None
            S.append(pts[j] if j is not None and pts[j] is not None else (np.nan, np.nan))
            if not ahead:
                s = S[-1]
                k = float(np.clip((y - 0.20) / 0.25, 0, 1))
                t = unit((0.80 - 0.12 * k, 0.60 + 0.13 * k)) if not np.isnan(s[0]) else np.zeros(2)
                W.append(s + t * rail if not np.isnan(s[0]) else (np.nan, np.nan))
                G.append(W[-1])
            low = [k for k in range(len(kinds)) if kinds[k] == "g" and run[k][0] < 45 and run[k][2][0] < -0.55]
            B.append(pts[min(low)] if low else (np.nan, np.nan))
        self.S, self.W, self.G, self.B = (np.array([np.asarray(p, float) for p in q]) for q in (S, W, G, B))

    def say(self):
        for y, s, w, g, b in zip(self.y, self.S, self.W, self.G, self.B):
            log(f"  y {y:+.2f}: side glass ends {s.round(3).tolist()}, windscreen or roof from {w.round(3).tolist()}, its glass {g.round(3).tolist()}, belt {b.round(3).tolist()}")


def pillar_trim(y, S, W, inward=0.024, lap_s=0.010, lap_w=0.020, radii=(0.0, 0.010, 0.016, 0.0), step=0.012):
    """The trim of the left pillar and roof rail as a Surface: at stations y the (x, z) of the side window's edge S and of the windscreen's edge W; it stands `inward` into the cabin and laps
    over both edges. Returns (Surface, points of its edge at the door, of its edge at the windscreen)."""
    cage, a_, b_ = [], [], []
    for yy, s, w, k in zip(y, S, W, np.broadcast_to(np.asarray(inward, float), (len(y),))):
        t = unit(w - s)
        n = np.array([t[1], -t[0]])                                       # into the cabin
        p = [s - t * lap_s + n * 0.0035, s - t * lap_s * 0.4 + n * k * 0.92, w + t * lap_w * 0.35 + n * k, w + t * lap_w + n * 0.0065]
        cage.append([(q[0], yy, q[1]) for q in p])
        a_.append(cage[-1][0])
        b_.append(cage[-1][-1])
    return loft(cage, list(radii), step, toward=(0.0, float(np.mean(y)), 0.1)), np.array(a_), np.array(b_)


def even_out(y, points, degree=4):
    """Edges scanned off a coarse old mesh step from triangle to triangle: a smooth curve through them instead (each coordinate a polynomial of y)."""
    t = (np.asarray(y) - np.mean(y)) / np.ptp(y)
    return np.stack([np.polyval(np.polyfit(t, points[:, k], degree), t) for k in range(points.shape[1])], 1)


def glass_edge(y, points):
    """The windscreen's edge along the pillar as a smooth line (n, 3) for border(): stations y, their (x, z)."""
    q = even_out(y, np.asarray(points, float), 3)
    t = np.linspace(y.max(), y.min(), 60)
    o = np.argsort(y)
    return np.stack([np.interp(t, y[o], q[o, 0]), t, np.interp(t, y[o], q[o, 1])], 1)


def mirrored(geo, turned=True):
    """The other side's piece (no print on it); its texture elsewhere."""
    g = geo.mirror(0)
    return g.shift_uv(0.137, 0.071) if turned else g


def border(car, line, inward, width=0.030, gap=0.0028, mat="C_Frit"):
    """The windscreen's black border: a strip just under the glass from a polyline (n, 3) near its edge inwards by `width` (inward: a direction in the plan, one or one a point)."""
    p = evenly(np.asarray(line, float), 0.02)
    d = np.broadcast_to(unit(np.asarray(inward, float)), p.shape) if np.ndim(inward) == 1 else np.stack([np.interp(np.linspace(0, 1, len(p)), np.linspace(0, 1, len(inward)), np.asarray(inward)[:, k]) for k in range(3)], 1)
    rows = []
    for k in np.linspace(0, 1, 4):
        q = p + d * width * k
        z = np.array([car.shell.glass_over(a, b, 0.0) or np.nan for a, b in q[:, :2]])
        ok = ~np.isnan(z)
        z = np.interp(np.arange(len(z)), np.flatnonzero(ok), z[ok]) if ok.any() else q[:, 2]
        rows.append(np.c_[q[:, :2], z - gap])
    g = strip(np.array(rows), mat=mat)
    n = np.cross(g.P[g.T[:, 1]] - g.P[g.T[:, 0]], g.P[g.T[:, 2]] - g.P[g.T[:, 0]])
    g = g if n[:, 2].sum() < 0 else g.flip()
    return g + g.flip().move(0, 0, 0.0006)                                    # its outer side too: black from outside, and it keeps the sun out


def eye_vent(r, ring="C_Silver", mat="C_Vent", dark="C_Dark", blades=7, spin=0.0, wide=0.0060, off=0.0018, depth=0.044, hub=0.30):
    """A round vent as super sports cars of the 2010s have them: a turned metal ring (thicker on one side by `off`), a black funnel, thin blades round a hub with a bright ring."""
    ri = r - wide
    a = lambda P: np.arctan2(P[:, 1], P[:, 0])
    def crescent(P):
        rr = np.hypot(P[:, 0], P[:, 1])
        k = np.clip((r - rr) / wide, 0, 1)
        return P * (1 - (off * k * (0.5 + 0.5 * np.cos(a(P) - math.radians(35))) / np.maximum(rr, 1e-6))[:, None] * (1, 1, 0))
    parts = [lathe(bent([(r, -0.006), (r, 0.0022), (r - wide * 0.32, 0.0042), (ri + 0.0006, 0.0018), (ri, -0.004)], [0, 0.0016, 0.0018, 0.0008, 0], 5), 96, mat=ring).split(0.004).map(crescent)]
    parts.append(lathe(bent([(ri + 0.0012, -0.0008), (ri - 0.0012, -0.0004), (ri - 0.0030, -0.006), (ri - 0.0050, -0.024)], [0, 0.0008, 0.004, 0], 5), 96, mat=mat))
    inner = ri - 0.0036
    o = circle(inner + 0.0004, 72)
    z = np.linspace(-0.020, -depth, 5)
    parts.append(strip(np.stack([np.c_[o, np.full(len(o), k)] for k in z])[:, ::-1], True, mat=dark) + sheet2(o, mat=dark, z=-depth))
    rh = r * hub
    for i in range(blades):
        b = plate(np.array([(rh * 0.7, -0.0055), (inner, -0.0075), (inner, 0.0075), (rh * 0.7, 0.0055)]), 0.0014, 0.0004, step=0.008, arc=2, mat=mat)
        parts.append(b.turn(34, (1, 0, 0)).move(0, 0, -0.0135).turn(i * 360.0 / blades + spin))
    parts.append(lathe(bent([(rh, -0.024), (rh, -0.0035), (rh * 0.86, -0.0012)], [0, 0.0022, 0], 5), 48, mat=mat))
    parts.append(lathe(bent([(rh * 0.87, -0.0016), (rh * 0.84, 0.0006), (rh * 0.62, 0.0008), (rh * 0.56, -0.0014)], [0, 0.0006, 0.0006, 0], 4), 48, mat=ring))
    parts.append(lathe(bent([(rh * 0.57, -0.0010), (rh * 0.30, -0.0020), (0.0, -0.0022)], 0.002, 4), 40, mat=dark))
    return Fitting(Geo.join(parts), Hole(circle(r - 0.0012, 72), 0.006, 0.0008))


def roof_lining(car, x=0.47, y0=-0.50, y1=0.42, gap=0.013, z0=0.30):
    """The roof's lining as a Surface: rays straight up from a grid in the cabin."""
    X_, Y_ = np.linspace(-x, x, 41), np.linspace(y0, y1, 40)
    G = np.stack(np.meshgrid(X_, Y_, indexing="ij"), -1)
    G = np.concatenate([G, np.full(G.shape[:2] + (1,), z0)], -1)
    return car.shell.lining(G, (0, 0, 1), gap, "body", 0.4, 4, toward=(0, 0, -0.2))


def belt(path, normals, width=0.047, thick=0.0012, mat="C_Belt"):
    """A seat belt's webbing along a path (n, 3), its face along the normals."""
    p = spline(np.asarray(path, float), 0.012)
    n = np.stack([np.interp(np.linspace(0, 1, len(p)), np.linspace(0, 1, len(normals)), np.asarray(normals, float)[:, k]) for k in range(3)], 1)
    return sweep(p, box2(width, thick, thick * 0.45, 2), up=unit(n), mat=mat)


def slim_header(car, head, wide=0.53, mat="C_Suede", pipe_mat="C_Hide"):
    """What closes the roof at the windscreen: a trim that hugs the roof's skin and ends in a nose of 13 mm under the glass's edge (head: (|x|, y) of that edge), the black border
    on the glass before it, and the two visors folded flat into the lining: from the driver's eye the glass begins as high as it can."""
    over = lambda x, y, what="body": car.shell.ray((x, y, 0.22), (0, 0, 1), what, True)
    edge = lambda x: float(np.interp(abs(x), head[:, 0], head[:, 1]))
    def roof_z(x, y):
        """The painted roof (or its band) over a place, not the mirror's foot that hangs there."""
        zs = [h[1][2] for h in (over(x + dx, y) for dx in (-0.09, 0.0, 0.09) if abs(x + dx) < wide + 0.02) if h]
        return max(zs) if zs else 0.47
    cage = []
    for x in np.linspace(-wide, wide, 27):
        ye = edge(x)
        zg = car.shell.glass_over(x, ye + 0.017, 0.1)
        zg = zg if zg is not None else roof_z(x, ye) - 0.010
        cage.append([(x, 0.300, roof_z(x, 0.300) - 0.0150), (x, ye - 0.040, min(roof_z(x, ye - 0.040), zg + 0.022) - 0.0150), (x, ye + 0.006, zg - 0.0105), (x, ye + 0.0150, zg - 0.0030)])
    c = np.array(cage)
    for k in range(4):                                                        # the scans step from triangle to triangle: a smooth arch through them
        c[:, k, 2] = np.polyval(np.polyfit(c[:, k, 0], c[:, k, 2], 6), c[:, k, 0])
    skin = loft(c, [0, 0.03, 0.006, 0], 0.012, (0, 0.2, -0.5), 6)
    car.add("Cabin_Roof", skin.lifted(wave(0.0004, 0.15, 2)).sheet(0.013, mat), 0.022)
    car.add("Cabin_Shade", shade(skin, 0.002), 0.12)
    front = np.array([(x, edge(x) + 0.010, 0.4) for x in np.linspace(-wide - 0.018, wide + 0.018, 34)])
    car.add("Cabin_Roof", border(car, front, (0, 1, 0), 0.026), 0.03)
    for s in (-1, 1):
        low = lambda x, y: skin.at([skin.find((s * x, y, 0.45))])[0][2] if y > 0.31 else roof_z(s * x, y) - 0.0150
        y1 = edge(0.34) - 0.046
        y0 = y1 - 0.118
        a, b, c_ = np.array([s * 0.33, y0, low(0.33, y0)]), np.array([s * 0.33, y1, low(0.33, y1)]), np.array([s * 0.20, (y0 + y1) / 2, low(0.20, (y0 + y1) / 2)])
        d = np.array([s * 0.43, (y0 + y1) / 2, low(0.43, (y0 + y1) / 2)])
        n = unit(np.cross(b - a, d - c_))
        n = n if n[2] < 0 else -n
        car.add("Cabin_Roof", visor(0.300, 0.118, 0.0110, 0.030, 0.0013, mat, pipe_mat).shift_uv(0.2 * s, 0.1).at(frame((a + b + c_ + d) / 4 + n * 0.0012, n, (0, 1, 0))), 0.022)


def backing(skin, v0, v1, deep=0.017, mat="C_Trim"):
    """A dark sheet behind a skin that is cut into panels: what one sees through their parting lines, instead of the old body's paint in the sun."""
    behind = skin.lifted(Lift(lambda uv: np.full(len(uv), -deep)))
    return behind.sheet(0.05, mat, u=skin.rows(0, 0.08, 24.0), v=skin.rows(1, 0.05, 24.0, v0, v1))


def region(*pieces, r=0.004, arc=5):
    """A closed outline from polylines one after the other (2D); only where one piece ends and the next begins is a corner, rounded by r. Counter-clockwise."""
    pts, rad = [], []
    for p in pieces:
        p = np.asarray(p, float).reshape(-1, 2)
        for i, q in enumerate(p):
            if pts and np.linalg.norm(pts[-1] - q) < 1e-5:
                rad[-1] = r
                continue
            pts.append(q)
            rad.append(r if i in (0, len(p) - 1) else 0.0)
    if np.linalg.norm(pts[0] - pts[-1]) < 1e-5:
        pts.pop()
        rad.pop()
    o = rounded(np.array(pts), np.array(rad), True, arc)
    return o if area2(o) > 0 else o[::-1]


def beside(curve, by):
    """A 2D polyline moved to its right-hand side by `by`."""
    c = np.asarray(curve, float)
    d = unit(np.gradient(c, axis=0))
    return c + by * np.stack([d[:, 1], -d[:, 0]], 1)


def on(skin, points, step=0.008):
    """A smooth curve on a skin through places of the car: (n, 2) coordinates."""
    return spline(np.array([skin.find(p) for p in points]), step)


def look(car, p, pitch=4.09, fov=50.0):
    """Where a place of the car stands in the seat's picture of 1920 x 1080 (x, y in pixels, the distance)."""
    d = np.asarray(p, float) - car.eye
    c, s, f = math.cos(math.radians(pitch)), math.sin(math.radians(pitch)), 540 / math.tan(math.radians(fov / 2))
    ahead, up = d[1] * c - d[2] * s, d[1] * s + d[2] * c
    return round(960 + f * d[0] / ahead), round(540 - f * up / ahead), round(float(np.linalg.norm(d)), 3)


def lip(outline, z=0.0, wide=0.0022, high=0.0009, mat="C_Vent"):
    """A fine frame along the edge of an inset in a Field's mesh: such an edge is only as straight as the voxels are small, and looked torn."""
    q = evenly(np.asarray(outline, float), 0.0030, True)
    k = np.radians(np.arange(0, 360, 36))
    return sweep(np.c_[q, np.full(len(q), z)], np.stack([wide * np.cos(k), high * np.sin(k)], 1), up=(0, 0, 1), closed=True, mat=mat)


def bake_without_thread(self, made, reach, samples, windows=0.0):
    """The library's _bake(), but the thread takes no light from the leather it lies on: a skin's few points that happened to lie under a stitch turned black, and light leather had dark blots along its
    seams. The thread takes the value of the leather under it."""
    from mathutils.kdtree import KDTree
    held = {}
    for n, m in made.items():
        t = np.isin(m["M"], [i for i, name in enumerate(m["names"]) if name == "C_Thread"])
        if t.any() and not t.all():
            held[n] = m["T"], m["M"], t
            m["T"], m["M"] = m["T"][~t], m["M"][~t]
    library_bake(self, made, reach, samples, windows)
    for n, (T, M, t) in held.items():
        m = made[n]
        m["T"], m["M"] = T, M
        skin, thread = np.unique(T[~t]), np.unique(T[t])
        kd = KDTree(len(skin))
        for i in skin:
            kd.insert(Vector(m["P"][i]), int(i))
        kd.balance()
        m["O"][thread] = m["O"][[kd.find(Vector(p))[1] for p in m["P"][thread]]]


library_bake = Cabin._bake
Cabin._bake = bake_without_thread


def outer_skin(car, step=0.008, x=0.96, y=(-0.80, 1.20), z=(-0.42, 0.62)):
    """The old body's outer skin as points and normals (n, 3): the first front faces that rays from outside meet (above, both sides, ahead, behind), panes included. What lies deeper than its
    surroundings (the bottom of a shut line, a slot) is left out: things there are meant to be seen."""
    tri = car.shell.tri
    tree = BVHTree.FromPolygons(tri.reshape(-1, 3).tolist(), np.arange(len(tri) * 3).reshape(-1, 3).tolist())
    face = unit(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]))
    xs, ys, zs = np.arange(-x, x, step), np.arange(*y, step), np.arange(*z, step)
    P, N = [], []
    for d, a, b, at in (((0, 0, -1), xs, ys, lambda u, v: (u, v, 0.0)), ((1, 0, -0.25), ys, zs, lambda u, v: (-0.6, u, v)), ((-1, 0, -0.25), ys, zs, lambda u, v: (0.6, u, v)),
                        ((0, -1, -0.35), xs, zs, lambda u, v: (u, 0.6, v)), ((0, 1, -0.35), xs, zs, lambda u, v: (u, -0.6, v))):
        d = unit(np.array(d, float))
        far, who = np.full((len(a), len(b)), np.nan), np.zeros((len(a), len(b)), int)
        for i, u in enumerate(a):
            for j, v in enumerate(b):
                o, gone = np.array(at(u, v)) - 3 * d, 0.0
                for _ in range(8):
                    hit = tree.ray_cast(Vector(o), Vector(d))
                    if hit[0] is None:
                        break
                    gone += hit[3]
                    if face[hit[2]] @ d < 0:
                        far[i, j], who[i, j] = gone, hit[2]
                        break
                    o, gone = np.array(hit[0]) + d * 2e-5, gone + 2e-5
        q = np.pad(far, 2, constant_values=np.nan)
        around = np.stack([q[2 + i:q.shape[0] - 2 + i, 2 + j:q.shape[1] - 2 + j] for i in range(-2, 3) for j in range(-2, 3)])
        with np.errstate(all="ignore"):
            import warnings
            warnings.simplefilter("ignore", RuntimeWarning)
            mid = np.nanmedian(around, 0)
        ok = ~np.isnan(far) & (far < mid + 0.004)
        i, j = np.nonzero(ok)
        P.append(np.array([at(a[k], b[m]) for k, m in zip(i, j)]) - 3 * d + far[ok][:, None] * d)
        N.append(face[who[ok]])
    return np.vstack(P), np.vstack(N), tree


def keep_in(car, nodes=("Cabin_Roof", "Cabin_Shade", "Cabin_Cover", "Cabin_Floor", "Cabin_Dash"), gap=(0.0030, 0.0012), leave=("C_Rubber", "C_Thread"), reach=0.035, most=0.030):
    """Nothing of the cabin may come through the old body's skin, or it lies on the roof as a dark scrap for everybody who looks at the car from outside: points beyond the skin, or nearer under it
    than `gap` (skins, dark sheets), go back under it. Last call before finish()."""
    from mathutils.kdtree import KDTree
    P, N, tree = outer_skin(car)
    kd = KDTree(len(P))
    for i, p in enumerate(P):
        kd.insert(Vector(p), i)
    kd.balance()
    lo, hi = P.min(0) - 0.05, P.max(0) + 0.05
    for node in nodes:
        entry = car.nodes.get(node)
        if entry is None:
            continue
        g_ = gap[1] if node in ("Cabin_Shade", "Cabin_Cover") else gap[0]
        n, worst, done = 0, 0.0, []
        for geo in entry["geo"]:
            free = np.zeros(len(geo.P), bool)
            under = np.full(len(geo.P), g_)
            under[geo.T[np.array([m == "C_Frit" for m in geo.names])[geo.M]].ravel()] = 0.0008     # printed on the pane itself, in two sheets that must not fall together
            keep = np.array([m in leave for m in geo.names])[geo.M]
            free[geo.T[~keep].ravel()] = True
            Q = geo.P.copy()
            for k in np.flatnonzero(free & ((Q > lo) & (Q < hi)).all(1)):
                p = was = Q[k].copy()
                for _ in range(3):
                    _, i, far = kd.find(Vector(p))
                    s = float((p - P[i]) @ N[i])
                    if far > reach or s <= -under[k] or s > most:
                        break
                    if s > 0.0004 and tree.ray_cast(Vector(p + N[i] * 3e-4), Vector(N[i]), 1.2)[0] is not None:
                        break                                                 # inside a window, over the belt: not come through
                    p = p - N[i] * (s + under[k])
                if p is not was:
                    n, worst = n + 1, max(worst, float(np.linalg.norm(p - geo.P[k])))
                    Q[k] = p
            done.append(geo.like(P=Q))
        entry["geo"] = done
        if n:
            log(f"{node}: {n} points put back under the body's skin (up to {worst * 1000:.1f} mm)")


def cover_paint(car, mat="C_Trim", gap=0.004, low=(-0.88, -0.80, -0.56), high=(0.88, 1.02, 0.60), sources=((-0.36, 0.02, 0.35), (0.36, 0.02, 0.35), (0.0, 0.05, 0.20), (0.0, -0.18, 0.36), (0.0, 0.45, 0.33), (-0.36, 0.56, -0.20),
                (0.36, 0.56, -0.20), (-0.36, 0.40, 0.25), (0.36, 0.40, 0.25)), rays=16000, wide=0.80):
    """Painted metal that can be seen from inside without looking through glass: the same triangles again, `gap` nearer, in a trim's colour. What the trims cover anyway lies behind them."""
    tree, pick = car.shell._bvh("all")
    k = np.arange(rays) + 0.5
    phi, z = k * math.pi * (3 - math.sqrt(5)), 1 - 2 * k / rays
    D = np.stack([np.sqrt(1 - z * z) * np.cos(phi), np.sqrt(1 - z * z) * np.sin(phi), z], 1)
    seen = {}
    for o in sources:
        for d in D:
            at, _, i, _ = tree.ray_cast(Vector(o), Vector(d), 1.6)
            if at is None or car.shell.kind[pick[i]] != "paint" or not all(a <= q <= b for a, q, b in zip(low, at, high)) or abs(at[0]) > wide and at[2] > 0:
                continue
            seen.setdefault(int(pick[i]), np.asarray(o, float))
    if not seen:
        return Geo.join([])
    T = car.shell.tri[list(seen)]
    n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
    back = ((np.array(list(seen.values())) - T.mean(1)) * n).sum(1) < 0
    T[back] = T[back][:, ::-1]
    n[back] *= -1
    P, inverse = np.unique(np.round(T.reshape(-1, 3), 5), axis=0, return_inverse=True)
    inverse = inverse.reshape(-1)
    N = np.zeros_like(P)
    np.add.at(N, inverse, np.repeat(unit(n) * np.sqrt(np.linalg.norm(n, axis=1))[:, None], 3, 0))
    log(f"  painted metal seen from inside: {len(T)} triangles covered")
    return Geo(P + unit(N) * gap, inverse.reshape(-1, 3), mat=mat).boxed()


# --- seats, floors ---------------------------------------------------------------------------------------------------------------------------------------------------------
def cushion(stations, profile, radii, step=0.012, toward=(0, 0.2, 2.0)):
    """A cushion's Surface: stations [(y, z, width factor, bolster factor, lean of the section)] along its middle from the front edge to the back, profile [(across, over)] in metres."""
    cage = []
    for (y, z, w, b, lean) in stations:
        c, s = math.cos(math.radians(lean)), math.sin(math.radians(lean))
        cage.append([(a * w, y + s * h * (b if h > 0 else 1), z + c * h * (b if h > 0 else 1)) for a, h in profile])
    return loft(cage, radii, step, toward, 6)


def both_ways(geo, long=0.012):
    """panel() makes long slivers of three neighbouring points of an outline; on a strongly curved skin such a sliver stands on edge and may show its back: those few get a front on both sides."""
    a, b, c = (geo.P[geo.T[:, k]] for k in range(3))
    f = np.cross(b - a, c - a)
    n = np.zeros_like(geo.P)
    for k in range(3):
        np.add.at(n, geo.T[:, k], f)
    size = np.linalg.norm(f, axis=1)
    reach = np.max([np.linalg.norm(b - a, axis=1), np.linalg.norm(c - b, axis=1), np.linalg.norm(a - c, axis=1)], 0)
    turned_ = ((unit(f) * unit(n[geo.T].sum(1))).sum(1) < 0.25) & (reach > long) & (size / reach < 0.006)
    log(f"  slivers closed from both sides: {int(turned_.sum())}")
    return geo + Geo(geo.P, geo.T[turned_][:, ::-1], geo.UV, C=geo.C, A=geo.A, M=geo.M[turned_], names=geo.names) if turned_.any() else geo


def seat(car, x, main="C_Hide", middle="C_Grey", side="C_Hide", thread="C_Thread", hip=(0.085, -0.335), flutes=5, node="Cabin_Seats", top=0.40, stitched=True):
    """A one-piece sports seat of a coupe round x: cushion, back with shoulders and headrest in one, their middles in another leather with cross flutes, piped by seams."""
    y0, z0 = hip
    prof = [(-0.262, -0.120), (-0.258, 0.020), (-0.236, 0.072), (-0.198, 0.066), (-0.158, 0.004), (0.158, 0.004), (0.198, 0.066), (0.236, 0.072), (0.258, 0.020), (0.262, -0.120)]
    rad = [0, 0.03, 0.026, 0.024, 0.04, 0.04, 0.024, 0.026, 0.03, 0]
    base_ = [(y0 + 0.500, z0 - 0.055, 0.90, 0.10, 0), (y0 + 0.488, z0 + 0.045, 0.93, 0.35, 0), (y0 + 0.440, z0 + 0.078, 0.96, 0.60, 0), (y0 + 0.330, z0 + 0.060, 1.0, 0.95, 0), (y0 + 0.180, z0 + 0.022, 1.0, 1.0, 0), (y0 + 0.040, z0 + 0.000, 0.98, 1.0, 0), (y0 - 0.05, z0 + 0.004, 0.96, 0.9, 0)]
    back_ = [(y0 + 0.055, z0 + 0.010, 0.96, 0.9, 78), (y0 + 0.030, z0 + 0.110, 0.99, 1.15, 76), (y0 - 0.010, z0 + 0.250, 1.0, 1.25, 73), (y0 - 0.050, z0 + 0.390, 0.98, 1.05, 73), (y0 - 0.088, z0 + 0.500, 0.90, 0.65, 74), (y0 - 0.112, z0 + 0.580, 0.66, 0.30, 76),
             (y0 - 0.122, z0 + 0.660, 0.55, 0.16, 80), (y0 - 0.140, top - 0.012, 0.50, 0.08, 84), (y0 - 0.175, top + 0.004, 0.46, 0.0, 100)]
    out = []
    for k, st in enumerate((base_, back_)):
        skin = cushion(st, prof, rad, 0.020, toward=(0, 0.35, 0.6))
        low, high = (0.055, skin.U - 0.06) if k == 0 else (0.075, skin.U * 0.66)
        across = lambda u, a, w: [skin.find((a * w, *np.array([np.interp(u / skin.U, np.linspace(0, 1, len(st)), [q[j] for q in st]) for j in (0, 1)])))]
        # The middle: between the bolsters' feet, narrower towards its ends.
        vs = [skin.find((a * 0.150, st[len(st) // 2][0], st[len(st) // 2][1] + 0.004))[1] for a in (-1, 1)]
        v0, v1 = min(vs), max(vs)
        mid = rounded([(low, v0 + 0.018), (high, v0 + 0.022), (high, v1 - 0.022), (low, v1 - 0.018)], [0.035, 0.05, 0.05, 0.035], True, 8)
        cuts = [np.array([(u, v0 + 0.014), (u, v1 - 0.014)]) for u in np.linspace(low, high, flutes + 2)[1:-1]]
        soft = skin.lifted(pad(mid, 0.006, 0.020), wave(0.0010, 0.14, 40 + k), *[groove(c, 0.0035, 0.0060) for c in cuts])
        whole = rect(0.002, 0.002, skin.U - 0.002, skin.V - 0.002, 0.02)
        body = skin.lifted(wave(0.0012, 0.16, 50 + k))
        o = offset(mid, 0.0007)
        out.append(both_ways(panel(body, whole, [Hole(o, 0.010, 0.0030, arc=3)], 0.002, 0.004, 0.046, arc=2, mat=main) + panel(soft, mid, (), 0.0030, 0.010, 0.038, arc=3, mat=middle)))
        if stitched:
            out.append(sewn(out[-1], body, offset(mid, 0.0075), 0.0092, 0.0066, 0.0010, closed=True, seed=60 + k, mat=thread))
    # The shell behind.
    rows = []
    for (y, z, w, b, lean) in back_[1:]:
        rows.append([(a * w, y - 0.085 - 0.03 * (1 - (a / 0.25) ** 2), z - 0.004) for a in np.linspace(-0.262, 0.262, 13)])
    r = np.array(rows)
    shell_ = strip(r, mat=side)
    n = np.cross(shell_.P[shell_.T[:, 1]] - shell_.P[shell_.T[:, 0]], shell_.P[shell_.T[:, 2]] - shell_.P[shell_.T[:, 0]])
    out += [shell_, shell_.flip().move(0, 0.003, 0)] if n[:, 1].sum() < 0 else [shell_.flip(), shell_.move(0, 0.003, 0)]
    return Geo.join(out).move(x, 0, 0)
