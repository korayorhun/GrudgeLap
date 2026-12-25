"""What the two small hatchbacks' cabins (cabin_hothatch.py, cabin_clio.py) have in common: a hood round the instruments, windscreen pillars, headers, roof rails, front seats, belts, a cassette radio's
parts. Uses cabin_lib only."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cabin_lib import *  # noqa: E402,F403

UP, AHEAD = np.array([0, 0, 1.0]), np.array([0, 1.0, 0])
smooth = lambda t: np.clip(t, 0, 1) ** 2 * (3 - 2 * np.clip(t, 0, 1))


def sizes(car, **size):
    """The longest edge a part may keep (add() keeps the smallest of all its pieces, which makes the plain ones needlessly fine)."""
    for name, s in size.items():
        if "Cabin_" + name in car.nodes:
            car.nodes["Cabin_" + name]["size"] = s


def facing(geo, toward):
    """The piece turned so that most of it faces a direction."""
    n = np.cross(geo.P[geo.T[:, 1]] - geo.P[geo.T[:, 0]], geo.P[geo.T[:, 2]] - geo.P[geo.T[:, 0]]).sum(0)
    return geo if n @ np.asarray(toward, float) > 0 else geo.flip()


def hood(o, L, B, lip=(0.012, 0.011, 0.010), mid=((0.010, 0.120, 0.0), (0.016, 0.035, 0.0), (0.010, 0.030, 0.0)), far=((0.004, 0.300, -0.062), (0.012, 0.075, 0.0), (0.008, 0.06, 0.0)), radii=(0, 0.003, 0.007, 0.05, 0),
         shrink=(0.92, 0.95), inner="C_Tunnel", outer="C_Smooth", seed=3, step=0.009, inside_at=0.006):
    """The hood round the instruments: o the opening's outline (2D, counter-clockwise) in the lip's plane L; B the plane the opening runs back to; lip: how thick the lip is above, at the flanks, below;
    mid, far: where the outer skin goes from there: (outwards, ahead, up) above, at the flanks, below. Returns (Geo, the outline at B in the car)."""
    n = outward(o)
    p = L[:3, 3] + o[:, :1] * L[:3, 0] + o[:, 1:] * L[:3, 1]
    out = n[:, :1] * L[:3, 0] + n[:, 1:] * L[:3, 1]
    top, low = smooth(np.clip(n[:, 1], 0, 1) * 1.15)[:, None], smooth(np.clip(-n[:, 1], 0, 1) * 1.15)[:, None]
    side = np.clip(1 - top - low, 0, 1)
    blend = lambda a: a[0] * top + a[1] * side + a[2] * low
    place = lambda t: p + out * blend([q[0] for q in t]) + AHEAD * blend([q[1] for q in t]) + UP * blend([q[2] for q in t])
    inner_ = L[:3, 3] + (o * shrink)[:, :1] * L[:3, 0] + (o * shrink)[:, 1:] * L[:3, 1]
    t = ((B[:3, 3] - B[:3, 2] * 0.004 - inner_) @ B[:3, 2]) / (AHEAD @ B[:3, 2])
    deep = inner_ + AHEAD * t[:, None]
    lip_ = p + out * blend(lip) + AHEAD * 0.0015
    s = loft(np.stack([deep, p, lip_, place(mid), place(far)], 1), list(radii), 0.008, ABOVE, closed=True)
    s = s.lifted(wave(0.0003, 0.15, seed, s.U))
    v = s.rows(1, step)
    edge = s.find(p[len(p) // 2])[1]
    way = math.copysign(1, s.find(lip_[len(p) // 2])[1] - edge)
    cut = v[np.argmin(np.abs(v - (edge - way * inside_at)))]
    a, b = (v[v <= cut], v[v >= cut]) if way > 0 else (v[v >= cut], v[v <= cut])
    u = s.rows(0, step)
    return s.sheet(mat=inner, u=u, v=a) + s.sheet(mat=outer, u=u, v=b), deep


def deep_plate(deep, F, z=0.0, trim=-0.0004):
    """The hood's inner end as a 2D outline in the plane F moved out by z: the instrument panel's border."""
    q = into(shifted(F, z=z), deep)[:, :2]
    return offset(q if area2(q) > 0 else q[::-1], trim)


def pillar(rows, mat, seal_at=None, up=(0.55, -0.2, -0.75), radii=(0, 0.012, 0.016, 0.004, 0), seed=51, step=0.012, toward=(-0.2, -0.3, 0.3)):
    """A windscreen pillar's trim: rows along the pillar from below upwards, each five points from the windscreen's glass over the pillar to the door's frame."""
    s = loft(rows, list(radii), 0.010, toward).lifted(wave(0.0005, 0.18, seed))
    made = panel(s, s.whole(0.001, 0.003), (), 0.0015, 0.006, step, mat=mat)
    if seal_at is not None:
        made += seal(evenly(spline(np.asarray(seal_at, float), 0.02), 0.02), up, 0.0060, 0.008)
    return made


def seat(car, x0, lean, middle, side, back, foot=(-0.340, -0.165), cushion=None, height=0.59, head=True, seams=True, stripes=None, pitch=0.0085, seed=71, ends=(0.0085, 0.0062, 0.0009), middle_w=0.150,
         head_mat=None, head_at=0.655, piping=None, bolster=1.0, base=-0.335):
    """A front seat: cushion, back, headrest. middle, side, back: materials. foot: (y, z) where the back meets the cushion. stripes: [(share from left, share to, material)] across the middle, else one
    piece."""
    d = np.array([0, -math.sin(math.radians(lean)), math.cos(math.radians(lean))])
    n = np.array([0, d[2], -d[1]])
    f = np.array([0, *foot])
    def across(y, z, w, b, up):
        pts = [(-w - 0.018, -0.085), (-w - 0.010, b - 0.012), (-w + 0.030, b + 0.004), (-middle_w - 0.008, 0.012), (0.0, 0.0), (middle_w + 0.008, 0.012), (w - 0.030, b + 0.004), (w + 0.010, b - 0.012), (w + 0.018, -0.085)]
        return [np.array([a, y, z]) + np.asarray(up) * h for a, h in pts]
    y0, z0 = foot
    st = cushion or ((0.490, -0.040, 0.215, 0.016, 1.8), (0.480, 0.015, 0.222, 0.030, 0.8), (0.430, 0.043, 0.232, 0.046, 0.0), (0.32, 0.039, 0.240, 0.060, -0.05), (0.18, 0.015, 0.244, 0.066, -0.12), (0.04, -0.013, 0.246, 0.066, -0.10), (-0.06, -0.025, 0.246, 0.060, 0.0))
    rad = [0, 0.030, 0.026, 0.040, 0.2, 0.040, 0.026, 0.030, 0]
    c = loft([across(y0 + y, z0 + z, w, b * bolster, unit((0, k, 1))) for y, z, w, b, k in st], rad, 0.012, (0, 0.1, 2.0))
    rows, k = [], height / 0.59
    for t, w, b in ((0.02, 0.235, 0.050), (0.10, 0.240, 0.070), (0.22, 0.244, 0.082), (0.34, 0.240, 0.076), (0.44, 0.226, 0.054), (0.52, 0.206, 0.034), (0.575, 0.180, 0.012), (0.590, 0.170, -0.030), (0.560, 0.170, -0.110)):
        p = f + d * t * k
        m = middle_w * min(1, w / 0.22)
        b = b * bolster if b > 0 else b
        rows.append([np.array([a, p[1], p[2]]) + n * h for a, h in [(-w - 0.018, -0.095), (-w - 0.010, b - 0.012), (-w + 0.030, b + 0.004), (-m, 0.014), (0.0, 0.0), (m, 0.014), (w - 0.030, b + 0.004), (w + 0.010, b - 0.012), (w + 0.018, -0.095)]])
    b_ = loft(rows, rad, 0.012, (0, 1.0, 0.6))
    out = Geo.join([])
    for s, tag in ((c, 0), (b_, 1)):
        mid_ = rows[3][4][1:] if tag else np.array([y0 + 0.32, z0 + 0.039])
        vs = [float(s.find((xx, *mid_))[1]) for xx in (-middle_w, middle_w)]
        lo, hi, m = min(vs), max(vs), 0.004
        way = 1 if vs[0] < vs[1] else -1
        parts = [(rect(m, m, s.U - m, lo - 0.0004, 0.005), side), (rect(m, hi + 0.0004, s.U - m, s.V - m, 0.005), side)]
        for a, b, mat in (stripes or [(0.0, 1.0, middle)]):
            a, b = (a, b) if way > 0 else (1 - b, 1 - a)
            parts.append((rect(m, lo + (hi - lo) * a + 0.0004, s.U - m, lo + (hi - lo) * b - 0.0004, 0.0042), mat))
        for o, mat in parts:
            outer = mat == side
            lifts = [pad(o, 0.006 if (o[:, 1].max() - o[:, 1].min()) > 0.05 else 0.0015, min(0.030, (o[:, 1].max() - o[:, 1].min()) * 0.45)), wave(0.0018, 0.14, seed + tag)]
            line = None
            if outer:
                e = (lo - 0.0080) if o[:, 1].max() < lo else (hi + 0.0080)
                line = np.array([(0.03, e), (s.U - 0.03, e)])
                lifts.append(groove(line, 0.0012, 0.002))
            lifts += [groove(np.array([(s.U * q, o[:, 1].min() + 0.002), (s.U * q, o[:, 1].max() - 0.002)]), 0.0030 if not outer else 0.0020, 0.006) for q in ((0.42, 0.72) if tag == 0 else (0.30, 0.55, 0.78))]
            q = s.lifted(*lifts)
            out += panel(q, o, (), 0.0035 if (o[:, 1].max() - o[:, 1].min()) > 0.03 else 0.0018, 0.012, 0.020, arc=3, mat=mat)
            if line is not None and seams:
                out += stitches(q, line, ends[0], ends[1], ends[2], 0.0 if tag else 0.006, seed=8)
    if head:
        top = f + d * head_at - n * 0.030
        block_ = bar(0.255, 0.150, 0.085, 0.034).melt(bar(0.180, 0.10, 0.10, 0.030, (0, -0.03, -0.01)), 0.02)
        out += block_.mesh(0.010, head_mat or side).at(frame(top, n, d))
        out += Geo.join([pipe(np.array([f + d * (head_at - 0.12) - n * 0.045 + (xx, 0, 0), f + d * (head_at - 0.04) - n * 0.045 + (xx, 0, 0)]), 0.0060, 14, mat="C_Chrome") for xx in (-0.055, 0.055)])
    shell_ = loft([[f + d * t * k - n * h + (a, 0, 0) for a, h in ((-0.250, 0.085), (-0.235, 0.120), (0.0, 0.135), (0.235, 0.120), (0.250, 0.085))] for t in (0.0, 0.15, 0.32, 0.46, 0.57)], [0, 0.03, 0.2, 0.03, 0], 0.03, (0, -2, 0.2))
    out += shell_.sheet(0.03, back)
    zf = f[2]
    for s_ in (-1, 1):
        out += facing(loft([[(s_ * a, y, z) for a, z in ((0.262, zf - 0.035), (0.258, zf - 0.105), (0.235, base))] for y in (y0 + 0.47, y0 + 0.24, y0, y0 - 0.12)], [0, 0.02, 0], 0.03, (s_ * 2, 0, -0.1)).sheet(0.03, back), (s_, 0, 0))
    out += facing(loft([[(a, y0 + 0.440, zf - 0.030), (a, y0 + 0.415, base)] for a in (-0.24, 0.0, 0.24)], 0.004, 0.03, (0, 2, -0.2)).sheet(0.03, back), (0, 1, 0))
    return out.move(x0, 0, 0)


def lining(car, x, y, z0, gap, mat, seed=61, step=0.028, far=0.5):
    """The roof's lining: rays straight up from a grid of the cabin's plan."""
    G = np.stack(np.meshgrid(np.linspace(-x, x, 31), np.linspace(y[1], y[0], 29), indexing="ij"), -1)
    G = np.concatenate([G, np.full(G.shape[:2] + (1,), z0)], -1)
    s = car.shell.lining(G, (0, 0, 1), gap, far=far, toward=(0, -0.2, 0.0)).lifted(wave(0.0012, 0.25, seed))
    return s, s.sheet(step, mat)
