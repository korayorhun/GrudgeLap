"""The water tower in the middle of the skid pad: Import/World/Steel/SM_WaterTower.glb, a "watersphere", the small towns' tank on one leg (Chicago Bridge &
Iron's of the fifties and later), 26 m high, white paint going to rust at its seams. It stands where the simulation has its column (world.json, kind Tower: 3 m
wide), so its foot is 3 m across and nothing else of it is within a car's reach. SM_WaterTowerFoot.glb is what it stands in: a ring of kerb with earth in it (small/left_tower_earth.glb, rural_left.py), the hatch
and the valves; SM_Bollard_A to D are the pipes that keep cars off it. built.py sets eight of them, each as solid as a power pole.

Usage: python steel_tower.py [tower] [foot] [bollards]            Axes: metres, y up, the origin on the ground under its middle."""
import math
import sys

import numpy as np

import steel_kit as k

UPRIGHT = dict(x=(1, 0, 0), y=(0, 0, -1), z=(0, 1, 0))      # a lathe's z axis stood up
WHITE, BAND = (0.96, 0.97, 0.94), (0.12, 0.21, 0.31)
FOOT, STEM, BALL, MIDDLE, LEG = 1.42, 0.86, 4.15, 21.3, 15.2


def turned(profile, seg): return k.lathe(profile, seg).moved(**UPRIGHT)


def outline():
    """(r, z) from the ground plate to the top of the ball."""
    foot = [(STEM + (FOOT - STEM) * (1 - z / 3.8) ** 2.3, z) for z in np.linspace(0.02, 3.8, 77)]
    stem = [(STEM, z) for z in np.arange(3.86, LEG, 0.06)]
    a0 = 0.62                                                 # where the neck runs out into the ball, measured from its lowest point
    p0, p1 = np.array([STEM, LEG]), np.array([BALL * math.sin(a0), MIDDLE - BALL * math.cos(a0)])
    t0, t1 = np.array([0.0, 2.4]), np.array([math.cos(a0), math.sin(a0)]) * 2.6
    t = np.linspace(0, 1, 40)[:, None]
    neck = (2 * t ** 3 - 3 * t ** 2 + 1) * p0 + (t ** 3 - 2 * t ** 2 + t) * t0 + (3 * t ** 2 - 2 * t ** 3) * p1 + (t ** 3 - t ** 2) * t1
    ball = [(BALL * math.sin(a), MIDDLE - BALL * math.cos(a)) for a in np.linspace(a0, math.pi - 0.02, 190)[1:]]
    return np.array(foot + stem + neck.tolist() + ball)


def ring(r, z, size, seg=160):
    """A weld's bead round the tower."""
    a = np.linspace(0, 2 * math.pi, seg + 1)
    pts = np.stack([r * np.cos(a), np.full_like(a, z), r * np.sin(a)], 1)
    return k.pipe(pts, size, 6)


KERB = (2.52, 2.80, 0.15)      # its inner and outer radius and its height over the asphalt
YELLOW, OLD = (0.80, 0.52, 0.035), (0.62, 0.49, 0.16)


def foot():
    """The ring of kerb the county's masons set round the leg when the pad was rolled, and what serves the tank below ground."""
    a = k.Asset("SM_WaterTowerFoot", 91)
    r0, r1, h = KERB
    # Nine stones of kerb, each cast by itself: open joints, one sunk, one pushed in by a wheel, corners gone.
    rng = np.random.default_rng(7)
    turn = np.r_[0.0, np.cumsum(rng.uniform(0.85, 1.2, 9))]
    turn *= 2 * math.pi / turn[-1]
    for i, (b0, b1) in enumerate(zip(turn, turn[1:])):
        gap = rng.uniform(0.004, 0.012)
        seg = max(10, int((b1 - b0) * r1 / 0.045))
        b = np.linspace(b0 + gap, b1 - gap, seg + 1)
        # The section from the outer foot over the top to the inner foot; the arrises are round and finely cut, for the chips are taken out of them.
        out = [(r1 + 0.012, -0.25), (r1 + 0.008, 0.0), (r1 + 0.004, 0.045), (r1, 0.09), (r1 - 0.002, h - 0.022), (r1 - 0.008, h - 0.008), (r1 - 0.022, h)]
        top = [(r, h + 0.002) for r in np.linspace(r1 - 0.06, r0 + 0.06, 5)]
        section = np.array(out + top + [(r0 + 0.022, h), (r0 + 0.008, h - 0.008), (r0 + 0.002, h - 0.022), (r0, 0.09), (r0, -0.05)])
        edge = np.array([0, 0, 0, 0.1, 0.8, 1, 0.8, 0.2, 0, 0, 0, 0.2, 0.8, 1, 0.8, 0.1, 0])
        x, z = section[:, 0], section[:, 1]
        P = np.stack([x[None] * np.cos(b)[:, None], np.broadcast_to(z, (seg + 1, len(z))), x[None] * np.sin(b)[:, None]], -1)
        m = len(z)
        j = (np.arange(seg)[:, None] * m + np.arange(m - 1)).ravel()
        f = np.concatenate([np.stack([j, j + 1, j + m + 1], 1), np.stack([j, j + m + 1, j + m], 1)])
        n = np.gradient(section, axis=0)
        n = np.stack([n[:, 1], -n[:, 0]], 1)
        n = n / np.linalg.norm(n, axis=1)[:, None]
        if n[3, 0] < 0:
            n = -n
        N = np.stack([n[None, :, 0] * np.cos(b)[:, None], np.broadcast_to(n[:, 1], (seg + 1, m)), n[None, :, 0] * np.sin(b)[:, None]], -1)
        run = np.r_[0, np.cumsum(np.linalg.norm(np.diff(section, axis=0), axis=1))]
        ends = np.zeros(seg + 1)
        ends[[0, 1, -2, -1]] = 1.0, 0.4, 0.4, 1.0
        E = np.maximum(edge[None], ends[:, None] * (z > 0.05))
        uv = np.stack(np.broadcast_arrays((b * r1)[:, None] + i * 0.37, run[None] + 0.2 * i), -1)
        stone = k.Part(P, N, uv, f, E)
        caps = []
        for q, s in ((0, -1.0), (seg, 1.0)):
            ring_ = P[q]
            mid = ring_.mean(0)
            t = np.array([-math.sin(b[q]), 0, math.cos(b[q])]) * s
            fan = np.array([(0, 1 + u, 2 + u) for u in range(m - 1)])
            caps.append(k.Part(np.vstack([mid, ring_]), np.broadcast_to(t, (m + 1, 3)), np.vstack([mid, ring_])[:, [0, 1]], fan, np.r_[0.0, E[q]]))
        stone = k.cast(k.join([stone] + caps), 40 + i, 0.005, 0.034 if i in (2, 5, 8) else 0.016, 0.20 if i in (2, 5, 8) else 0.10)
        push = np.array([math.cos(b.mean()), 0.0, math.sin(b.mean())]) * (-0.05 if i == 4 else rng.normal(0, 0.006)) + np.array([0, -0.035 if i == 6 else rng.uniform(-0.012, 0.004), 0])
        stone.v = stone.v + push
        # What is left of a coat of yellow on the outer face and the arris: vertex colour, so that it goes where the concrete has gone.
        out_ = np.hypot(stone.v[:, 0], stone.v[:, 2]) > r1 - 0.10
        worn = k.fbm(stone.v * 5.0, 3, 50) + 0.45 * k.vnoise(stone.v * 23.0, 51)
        paint = out_ * k.smooth(0.02, 0.22, worn + 0.10 - 1.1 * stone.e) * (stone.v[:, 1] > 0.03)
        grey = np.array([0.80, 0.78, 0.72])
        dirt = k.smooth(0.10, 0.0, stone.v[:, 1])[:, None]
        tint = (grey + (np.array([0.95, 0.66, 0.10]) - grey) * 0.72 * paint[:, None]) * (1 - 0.45 * dirt)
        a.add(stone, "W_Steel_Concrete", tint, vary=0.06)
    # Under the overflow's mouth (main, d = 0.7): the block that takes the splash, hollowed, green and black.
    d = 0.7
    side, across = np.array([math.cos(d), 0, math.sin(d)]), np.array([-math.sin(d), 0, math.cos(d)])
    X, Z = np.meshgrid(np.linspace(-0.17, 0.17, 15), np.linspace(1.70, 2.46, 31))
    y = 0.155 - 0.045 * np.exp(-(X / 0.085) ** 2) - 0.02 * k.smooth(1.8, 2.46, Z)
    P = side * Z[..., None] + across * X[..., None] + np.array([0, 1.0, 0]) * y[..., None]
    j = (np.arange(30)[:, None] * 15 + np.arange(14)).ravel()
    block = k.Part(P, np.broadcast_to([0, 1.0, 0], P.shape), np.stack([X, Z], -1), np.concatenate([np.stack([j, j + 1, j + 16], 1), np.stack([j, j + 16, j + 15], 1)]), np.zeros(P.shape[:2]))
    wet = np.exp(-(X / 0.10) ** 2).ravel()[:, None]
    a.add(k.cast(block, 71, 0.004), "W_Steel_Concrete", np.array([0.62, 0.60, 0.54]) * (1 - 0.72 * wet) + np.array([0.12, 0.15, 0.07]) * 0.72 * wet)
    for q in (-1, 1):
        a.add(k.plate(k.rect(0.76, 0.16), 0.02, side * 2.08 + across * q * 0.17 + np.array([0, 0.075, 0]), x=side, y=(0, 1, 0), r=0.004), "W_Steel_Concrete", (0.55, 0.53, 0.48))
    # The hatch to the valves of the riser: a frame of concrete, a steel lid with a bent handle and a lock, standing out of the earth in the ring.
    d = -1.05
    side, across = np.array([math.cos(d), 0, math.sin(d)]), np.array([-math.sin(d), 0, math.cos(d)])
    at = side * 2.06
    box = k.cast(slab(0.74, 0.74, -0.25, 0.23), 81, 0.004, 0.018, 0.12)
    a.add(k.Part(box.v @ np.array([across, (0, 1, 0), side]) + at, box.n @ np.array([across, (0, 1, 0), side]), box.uv, box.f, box.e), "W_Steel_Concrete", (0.80, 0.78, 0.72))
    lid = k.plate(k.rect(0.62, 0.62), 0.014, at + np.array([0, 0.236, 0]), x=across, y=-side, r=0.003, sub=0.05)
    a.add(lid, "W_Steel_Paint", (0.20, 0.27, 0.24), wear=0.38)
    # The tread on the lid: short ribs, each way in turn.
    for u in np.arange(-0.27, 0.28, 0.06):
        for v in np.arange(-0.27, 0.28, 0.06):
            way = across if int(round((u + v) / 0.06)) % 2 else side
            c = at + across * u + side * v + np.array([0, 0.2515, 0])
            a.add(k.tube(c - way * 0.018, c + way * 0.018, 0.0032, 5), "W_Steel_Paint", (0.20, 0.27, 0.24), wear=0.55, vary=0)
    grip = [at + across * x + side * 0.23 + np.array([0, y, 0]) for x, y in ((-0.07, 0.25), (-0.066, 0.29), (0.066, 0.295), (0.07, 0.25))]
    a.add(k.pipe(np.array(grip), 0.007, 8), "W_Steel_Galv", wear=0.4)
    a.rust(np.array([at + across * 0.31 * q + np.array([0, 0.235, 0]) + side * 0.1 for q in (-1, 1)]), 0.9, 0.05, 0.4)
    # Out on the asphalt the main's valve: a square of old concrete, level with the road, a cast cover in it.
    at = np.array([-4.35, 0.0, 2.55])
    flat = k.cast(slab(1.05, 0.95, -0.20, 0.010), 83, 0.0025, 0.012, 0.15)
    a.add(k.Part(flat.v @ rot(17.0) + at, flat.n @ rot(17.0), flat.uv, flat.f, flat.e), "W_Steel_Concrete", (0.52, 0.51, 0.48))
    cover = turned([(0.315, 0.004), (0.315, 0.013), (0.315, 0.013), (0.302, 0.0145), (0.302, 0.0145), (0.296, 0.011), (0.296, 0.011), (0.0, 0.0125)], 48)
    a.add(k.Part(cover.v + at, cover.n, cover.uv, cover.f, cover.e), "W_Steel_Paint", (0.10, 0.095, 0.09), wear=0.62)
    for u in np.arange(-0.24, 0.25, 0.048):
        for v in np.arange(-0.24, 0.25, 0.048):
            if math.hypot(u, v) < 0.265:
                c = at + np.array([u, 0.0135, v])
                a.add(k.tube(c - (0.012, 0, 0), c + (0.012, 0, 0), 0.0035, 4), "W_Steel_Paint", (0.10, 0.095, 0.09), wear=0.7, vary=0)
    ground = np.array([(-30.0, 0, -30), (30, 0, -30), (30, 0, 30), (-30, 0, 30)]), np.array([(0, 2, 1), (0, 3, 2)])
    a.finish(ground=ground, ao=(0.12, 1.2), samples=32, grime=0.8)


def rot(degrees):
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    return np.array([(c, 0, s), (0, 1, 0), (-s, 0, c)])


def slab(w, d, y0, y1, step=0.05):
    """A block of concrete with arrises a few millimetres round, cut finely enough to be chipped (steel_kit.cast)."""
    e = 0.012
    line = lambda n: np.r_[-n / 2, -n / 2 + e, np.linspace(-n / 2 + e, n / 2 - e, max(2, int(n / step)) + 1)[1:-1], n / 2 - e, n / 2]
    parts = []

    def face(U, V, put, normal):
        u, v = np.meshgrid(U, V)
        P = put(u, v)
        m, n = len(U), len(V)
        j = (np.arange(n - 1)[:, None] * m + np.arange(m - 1)).ravel()
        rim = np.maximum(np.isin(u, U[[0, -1]]), np.isin(v, V[[0, -1]])).astype(float)
        parts.append(k.Part(P, np.broadcast_to(normal, P.shape), np.stack([u, v], -1), np.concatenate([np.stack([j, j + 1, j + m + 1], 1), np.stack([j, j + m + 1, j + m], 1)]), rim))
    up = np.array([y0, 0.5 * (y0 + y1), y1 - e, y1])
    face(line(w), line(d), lambda u, v: np.stack([u, np.full_like(u, y1), v], -1), (0, 1.0, 0))
    for s in (-1.0, 1.0):
        face(line(w), up, lambda u, v, s=s: np.stack([u, v, np.full_like(u, s * d / 2)], -1), (0, 0, s))
        face(line(d), up, lambda u, v, s=s: np.stack([np.full_like(u, s * w / 2), v, u], -1), (s, 0, 0))
    return k.join(parts)


def bollards():
    """Lengths of old casing set in the ground and filled with concrete, painted yellow whenever somebody thought of it. The foot at the origin; the lean is the car's that hit it last, towards -z."""
    ground = np.array([(-9.0, 0, -9), (9, 0, -9), (9, 0, 9), (-9, 0, 9)]), np.array([(0, 2, 1), (0, 3, 2)])
    for i, (r, top, lean, kink, paint) in enumerate(((0.084, 1.04, 3.0, 0.0, YELLOW), (0.084, 0.96, 11.0, 0.0, YELLOW), (0.070, 1.16, 5.0, 0.0, OLD), (0.070, 1.02, 7.0, 21.0, YELLOW))):
        a = k.Asset(f"SM_Bollard_{'ABCD'[i]}", 95 + i)
        ys = np.r_[np.linspace(-0.30, 0.0, 5), np.linspace(0.02, top, 48)]
        seg = 28
        # Dented where bumpers meet it, bent above the ground if it was hit hard.
        ang = np.linspace(0, 2 * math.pi, seg + 1)
        dent = 0.35 * r * np.exp(-((ys - 0.52) / 0.07) ** 2)[:, None] * np.clip(np.cos(ang - math.pi / 2), 0, 1)[None] ** 2 * (1.0 if i in (1, 3) else 0.25)
        R = r - dent
        over = np.clip(ys - 0.18, 0, None)
        q = np.radians(kink) * k.smooth(0.16, 0.42, ys)
        back = np.cumsum(np.r_[0, np.diff(ys) * np.sin(q[1:])])
        high = np.r_[ys[0], ys[0] + np.cumsum(np.diff(ys) * np.cos(q[1:]))]
        P = np.stack([R * np.cos(ang)[None], np.broadcast_to(high[:, None], R.shape), R * np.sin(ang)[None] - back[:, None]], -1)
        N = np.stack([np.cos(ang)[None].repeat(len(ys), 0), np.zeros(R.shape), np.sin(ang)[None].repeat(len(ys), 0)], -1)
        m = seg + 1
        j = (np.arange(len(ys) - 1)[:, None] * m + np.arange(seg)).ravel()
        skin = k.Part(P, N, np.stack(np.broadcast_arrays(ang[None] * r, ys[:, None]), -1), np.concatenate([np.stack([j, j + 1, j + m + 1], 1), np.stack([j, j + m + 1, j + m], 1)]), np.zeros(R.shape))
        # The paint stands in layers: worn through to an older, paler one, and to the steel at the height of bumpers and at the foot.
        v = skin.v
        hit = np.exp(-((v[:, 1] - 0.52) / 0.16) ** 2) * (0.55 + 0.45 * np.sin(np.arctan2(v[:, 2] + 0.0, v[:, 0])))
        old = k.fbm(v * np.array([9, 6, 9]) + 3.0 * i, 3, 60 + i) + 0.35 * k.vnoise(v * 41.0, 61 + i)
        pale = k.smooth(0.05, 0.25, old)[:, None]
        bare = np.clip(k.smooth(0.30, 0.55, old + 0.55 * hit + 0.30 * k.smooth(0.16, 0.0, v[:, 1])), 0, 1)
        tint = np.asarray(paint) * (1 - 0.5 * pale) + np.array([0.60, 0.52, 0.30]) * 0.5 * pale
        black = (hit * (k.vnoise(v * np.array([3, 60, 3]), 70 + i) > 0.15))[:, None]
        a.add(skin, "W_Steel_Paint", tint * (1 - 0.65 * black), wear=0.06 + 0.86 * bare, flat=True)
        # The concrete in it, domed by the trowel.
        end = np.array([0.0, high[-1], -back[-1]])
        tip = np.array([0.0, math.cos(q[-1]), -math.sin(q[-1])])
        dome = k.lathe([(r * 0.96, -0.01), (r * 0.93, 0.006), (r * 0.70, 0.026), (r * 0.36, 0.036), (0.0, 0.039)], 24)
        fwd = np.cross((1.0, 0, 0), tip)
        a.add(k.cast(dome.moved(end, (1, 0, 0), fwd, tip), 66 + i, 0.003), "W_Steel_Concrete", (0.80, 0.74, 0.55) if i != 2 else (0.72, 0.70, 0.64))
        a.rust(np.stack([r * np.cos(ang[::3]), np.full(len(ang[::3]), 0.10), r * np.sin(ang[::3])], 1), 0.6, 0.03, 0.2)
        t = math.radians(lean)
        M = np.array([(1, 0, 0), (0, math.cos(t), -math.sin(t)), (0, math.sin(t), math.cos(t))]) @ np.eye(3)
        for p, *_ in a.parts:
            p.v = p.v @ M
            p.n = p.n @ M
        a.sources = [np.c_[s_[:, :3] @ M, s_[:, 3:]] for s_ in a.sources]
        # The collar of concrete it was set in, level with the asphalt.
        ring_ = turned([(0.24, -0.10), (0.24, 0.004), (0.232, 0.010), (0.232, 0.010), (r * 1.02, 0.016)], 40)
        a.add(k.cast(ring_, 67 + i, 0.004, 0.012, 0.2), "W_Steel_Concrete", (0.60, 0.58, 0.53))
        a.finish(ground=ground, ao=(0.08, 0.8), samples=32)


def main():
    t = k.Asset("SM_WaterTower", 77)
    line = outline()
    body = turned(line, 220)
    # The blue band the county painted round the ball's waist, long chalked: a colour of the same skin, for two skins a finger apart flicker from afar.
    waist = np.abs(body.v[:, 1] - MIDDLE) < 0.56
    tint = np.where(waist[:, None], BAND, WHITE)
    # What the rain has washed down the leg in broad grey runs, and what it has splashed up from the ground against its foot: pure white from top to bottom it stood there like a thing just delivered.
    v, round_ = body.v, np.arctan2(body.v[:, 2], body.v[:, 0])
    run = k.smooth(0.02, 0.42, k.fbm(np.stack([np.cos(round_) * 6.0, v[:, 1] * 0.16, np.sin(round_) * 6.0], 1), 3, 91)) * (0.35 + 0.65 * k.smooth(LEG + 1.5, LEG - 1.5, v[:, 1]))
    splash = k.smooth(1.15, 0.05, v[:, 1] + 0.45 * k.fbm(np.stack([np.cos(round_) * 3.0, v[:, 1] * 0.8, np.sin(round_) * 3.0], 1), 3, 92))
    for much, colour in ((0.30 * run, (0.47, 0.455, 0.40)), (0.62 * splash, (0.46, 0.385, 0.29))):
        tint = tint * (1 - much[:, None]) + np.array(colour) * much[:, None]
    t.add(body, "W_Steel_Paint", tint, flat=True)
    # The seams: the plates' courses round the stem and the ball, the ball's petals.
    up = np.cumsum(np.r_[0, np.linalg.norm(np.diff(line, axis=0), axis=1)])
    for s in np.arange(2.4, up[-1] - 1.0, 2.4):
        r, z = np.interp(s, up, line[:, 0]), np.interp(s, up, line[:, 1])
        t.add(ring(r, z, 0.011), "W_Steel_Paint", WHITE, wear=0.10)
        # Here and there along a seam the paint has let go; evenly spaced they would read as bricks from afar.
        b = np.random.default_rng(int(s * 100)).uniform(0, 2 * math.pi, max(1, int(2 * math.pi * r / 3.2)))
        t.rust(np.stack([r * np.cos(b), np.full_like(b, z), r * np.sin(b)], 1), 0.24, 0.028, 1.3)
    for i in range(12):
        b = i * math.pi / 6
        x = np.linspace(0.75, math.pi - 0.25, 60)
        pts = np.stack([BALL * np.sin(x) * math.cos(b), MIDDLE - BALL * np.cos(x), BALL * np.sin(x) * math.sin(b)], 1)
        seam = k.pipe(pts, 0.009, 6)
        t.add(seam, "W_Steel_Paint", np.where((np.abs(seam.v[:, 1] - MIDDLE) < 0.56)[:, None], BAND, WHITE), wear=0.10, flat=True)
    # The foot: a base ring with its bolts on a round of concrete.
    t.add(turned([(FOOT + 0.10, 0.0), (FOOT + 0.10, 0.045), (FOOT + 0.10, 0.045), (FOOT - 0.05, 0.045)], 96), "W_Steel_Paint", WHITE, wear=0.3)
    c = np.arange(20) * 2 * math.pi / 20
    t.bolts(np.stack([(FOOT + 0.055) * np.cos(c), np.full(20, 0.045), (FOOT + 0.055) * np.sin(c)], 1), (0, 1, 0), 0.036, nut=True, bleed=0.6)
    t.add(k.cast(turned([(1.62, -0.60), (1.62, -0.03), (1.60, 0.0), (1.60, 0.0), (1.30, 0.0)], 72), 5, 0.004), "W_Steel_Concrete", (0.95, 0.94, 0.90))
    # What sixty winters have run down it: from the neck, where the ball's rain gathers, and from the seams, long thin tears of rust and grey; the sun's side has fewer, for it dries first.
    rng = np.random.default_rng(12)
    for z, count, strength, width, long in ((LEG + 0.7, 26, 0.34, 0.055, 6.5), (LEG - 1.9, 16, 0.42, 0.035, 4.0), (9.6, 12, 0.46, 0.030, 3.2), (4.8, 12, 0.50, 0.030, 2.4), (2.4, 14, 0.62, 0.028, 1.5)):
        b = rng.uniform(0, 2 * math.pi, count)
        r = np.interp(z, line[:, 1], line[:, 0])
        t.rust(np.stack([r * np.cos(b), np.full(count, z), r * np.sin(b)], 1), strength, width, long)
    # The door in the foot, its frame following the flare; the lamp over it; the pipe that carries off what overflows.
    door = k.Part(*[getattr(k.plate(k.rect(0.62, 1.55), 0.03, r=0.004, sub=0.08), n) for n in ("v", "n", "uv", "f", "e")])
    lean = math.atan2(np.interp(0.4, line[:80, 1], line[:80, 0]) - np.interp(1.9, line[:80, 1], line[:80, 0]), 1.5)
    out = np.array([0.0, math.sin(lean), math.cos(lean)])
    along = np.array([0.0, math.cos(lean), -math.sin(lean)])
    # The leg is hollow along its height and round across: a flat door on it needs a casing, or the skin comes through at its corners.
    q = np.linspace(-0.86, 0.86, 30)
    skin = np.array([np.sqrt(np.interp(1.12 + v * math.cos(lean), line[:80, 1], line[:80, 0]) ** 2) + v * math.sin(lean) for v in q])
    at = np.array([0.0, 1.12, skin.max() + 0.018])
    t.add(k.Part(door.v @ np.array([(1, 0, 0), along, out]) + at, door.n @ np.array([(1, 0, 0), along, out]), door.uv, door.f, door.e), "W_Steel_Paint", (0.50, 0.52, 0.50), wear=0.12)
    east = np.array([1.0, 0.0, 0.0])
    corners = [at + x * east + y * along - out * 0.055 for x, y in ((-0.345, -0.82), (-0.345, 0.82), (0.345, 0.82), (0.345, -0.82), (-0.345, -0.82))]
    for a, b in zip(corners, corners[1:]):
        t.add(k.beam(k.rhs(0.045, 0.17, 0.006), a, b, up=out, step=0.1, caps=True), "W_Steel_Paint", WHITE, wear=0.12)
    t.rust(np.array([at + x * east + y * along + out * 0.03 for x, y in ((-0.33, -0.55), (-0.33, 0.55), (0.30, 0.02), (0.1, 0.80), (-0.2, 0.80))]), 0.8, 0.03, 0.7)
    t.add(k.tube(at + 0.22 * np.array([1.0, 0, 0]) + out * 0.02, at + 0.22 * np.array([1.0, 0, 0]) + out * 0.075, 0.018, 10, caps=True), "W_Steel_Galv", wear=0.2)
    d = 0.7
    side = np.array([math.cos(d), 0.0, math.sin(d)])
    run = [side * (np.interp(z, line[:, 1], line[:, 0]) + 0.13) + np.array([0, z, 0]) for z in np.r_[np.linspace(16.6, 3.9, 60), np.linspace(3.8, 0.55, 40)]]
    run += [run[-1] + side * x + np.array([0, -y, 0]) for x, y in ((0.03, 0.09), (0.10, 0.17), (0.19, 0.22), (0.30, 0.24))]
    t.add(k.pipe(np.array(run), 0.055, 14, caps=True), "W_Steel_Paint", WHITE, wear=0.06)
    for z in np.arange(1.6, 16.0, 2.4):
        r = np.interp(z, line[:, 1], line[:, 0])
        t.add(k.beam(k.flat(0.06, 0.01), side * (r - 0.02) + np.array([0, z, 0]), side * (r + 0.10) + np.array([0, z, 0])), "W_Steel_Paint", WHITE, wear=0.35)
        t.rust(side * (r + 0.01) + np.array([0, z, 0]), 0.8, 0.05, 1.4)
    # The top: hatch, vent, the rail round them, the red lamp for the airmen.
    top = MIDDLE + BALL
    t.add(turned([(0.34, top - 0.05), (0.34, top + 0.16), (0.34, top + 0.16), (0.40, top + 0.17), (0.40, top + 0.21), (0.40, top + 0.21), (0.0, top + 0.27)], 32), "W_Steel_Paint", WHITE, wear=0.15)
    for i in range(10):
        b = i * math.pi / 5
        foot = np.array([1.15 * math.cos(b), MIDDLE + math.sqrt(BALL ** 2 - 1.15 ** 2) - 0.02, 1.15 * math.sin(b)])
        t.add(k.tube(foot, foot + (0, 1.1, 0), 0.021, 8, caps=True), "W_Steel_Paint", WHITE, wear=0.1)
        t.rust(foot, 0.7, 0.05, 1.2)
    for h in (0.55, 1.08):
        t.add(ring(1.15, MIDDLE + math.sqrt(BALL ** 2 - 1.15 ** 2) - 0.02 + h, 0.019, 60), "W_Steel_Paint", WHITE, wear=0.08)
    t.add(k.tube((0.62, top - 0.1, 0), (0.62, top + 0.9, 0), 0.02, 8), "W_Steel_Galv")
    t.add(k.lathe([(0.055, 0.0), (0.07, 0.02), (0.075, 0.10), (0.05, 0.17), (0.0, 0.19)], 16).moved(o=(0.62, top + 0.9, 0), **UPRIGHT), "W_Steel_Lens", (0.55, 0.02, 0.015), keep=True)
    ground = np.array([(-30.0, 0, -30), (30, 0, -30), (30, 0, 30), (-30, 0, 30)]), np.array([(0, 2, 1), (0, 3, 2)])
    t.finish(ground=ground, ao=(0.25, 3.0), samples=32, grime=0.55)


if __name__ == "__main__":
    for name, make in (("tower", main), ("foot", foot), ("bollards", bollards)):
        if not sys.argv[1:] or name in sys.argv[1:]:
            make()
