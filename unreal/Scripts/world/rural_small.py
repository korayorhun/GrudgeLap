"""The small things of a farm road: Import/World/Rural/small/*.glb. Usage: python rural_small.py [name ...]

mailbox_1..4 (their doors look along +z, towards the road), stock_tank, gate_wood and gate_steel (they fill one 3 m bay of fence, x 0..3,
as the fences' panels do), cattle_guard (3.8 m across x, driven over along z), pipe_line (9.1 m of hand-moved irrigation pipe along x),
pipe_stack, wheel_line (12.2 m of side-roll sprinkler along x), post_pile, hay_rake (a horse-drawn dump rake left to rust).
Origins are on the ground. The tyres of the same folder come from rural_scans.py."""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rural_cars import FRONT, PAINT, PLAN, RUST, SIDE, STEEL, WOOD, _bent, flaking, letters, ribbon, rusty, stain
from rural_lib import ROOT, TAU, Mesh, bolt, box, curve, extrude, grid_faces, grid_line, lathe, lin, log, loft, matrix, mix, noise, normals_of, peel, plank, rivets, rotation, rounded, sheet, smooth, stones, tube, unit, write_glb

OUT = os.path.join(ROOT, "small")
SOIL = np.array([0.36, 0.28, 0.20])
ZINC = np.array([0.50, 0.51, 0.515])


def settle_dust(m, seed, low=0.45, high=0.25, reach=0.5, skip=()):
    """Splashed earth from below, dust on what faces upwards."""
    scan = {PAINT: 1.0, RUST: np.array([0.36, 0.20, 0.13]), WOOD: np.array([0.50, 0.48, 0.44])}
    for b in m.blocks:
        if b["m"] not in scan or b["tag"] in skip:
            continue
        p, n = b["p"], b["n"]
        g = noise(p, (9, 6, 9), seed, 3)
        k = np.clip(low * (1 - smooth(0.0, reach, p[:, 1] + 0.25 * g * reach)) + high * smooth(0.6, 0.95, n[:, 1]) * (0.6 + 0.7 * g), 0, 0.85)
        b["c"][:, :3] = mix(b["c"][:, :3], np.clip(SOIL * 1.15 / scan[b["m"]], 0, 1), k * (0.5 if b["m"] == RUST else 1))
    return m


# ---- mail boxes ------------------------------------------------------------------------------------------------------------------------

def mailbox(seed, colour, number, flag=0, ajar=0.0, dent=0.012, share=0.05, scale=1.0, ink=(0.03, 0.03, 0.03), rows=(0.10,)):
    """A rural box of sheet steel, 0.17 by 0.22 by 0.50 m, its foot at y = 0, the door at +z."""
    rng = np.random.default_rng(seed)
    m = Mesh()
    w, h, half = 0.0825 * scale, 0.225 * scale, 0.245 * scale
    a = np.linspace(0, np.pi, 15)
    arch = np.concatenate([[(w, y) for y in np.linspace(0, h - w, 8)[:-1]], np.stack([w * np.cos(a), h - w + w * np.sin(a)], 1), [(-w, y) for y in np.linspace(h - w, 0, 8)[1:]]])
    floor = np.stack([np.linspace(-w, w, 8)[1:-1], np.zeros(6)], 1)
    ring = np.concatenate([arch, floor])
    zs = grid_line(-half, half, 0.012)
    bead = lambda z: sum(0.0028 * np.exp(-((z - q * half) / 0.006) ** 2) for q in (-0.86, -0.78, 0.80, 0.88))
    bare = flaking(seed, share, lambda p: 0.8 * (1 - smooth(0.0, 0.05, p[:, 1])), 3.0)
    run = stain(bare, 0.10, 6)

    def paint(p):
        f = noise(p, (7, 5, 7), seed + 1, 3)
        c = np.asarray(colour) * (1 + 0.10 * f)[:, None]
        return np.clip(mix(c, np.array([0.21, 0.10, 0.055]), 0.6 * run(p)), 0, 1)
    sec = np.stack([np.stack([ring[:, 0] * (1 + bead(z) / w), ring[:, 1] * (1 + bead(z) / h), np.full(len(ring), z)], 1) for z in zs])
    p = sec.reshape(-1, 3)
    # Bats and snow ploughs leave their marks.
    for _ in range(3):
        o = np.array([rng.choice([-1, 1]) * w, rng.uniform(0.3, 0.9) * h, rng.uniform(-0.8, 0.8) * half])
        d = np.exp(-((p - o) ** 2).sum(1) / (0.055 * scale) ** 2)
        p = p - np.stack([np.sign(o[0]) * d * dent * rng.uniform(0.5, 1.6), 0.3 * d * dent, 0 * d], 1)
    loft(m, PAINT, p.reshape(sec.shape), paint(p).reshape(len(zs), len(ring), 3), caps=False, hard=(0, len(arch) - 1), tag="box")
    if ajar:                                               # the sheet's other side, seen through the open door
        q = (p - (0, h / 2, 0)) * (1 - 0.0005 / w, 1 - 0.0010 / h, 1) + (0, h / 2, 0)
        loft(m, PAINT, q.reshape(sec.shape), 0.7 * paint(p).reshape(len(zs), len(ring), 3), caps=False, hard=(0, len(arch) - 1), flip=True, tag="box")
    face = lambda k: np.stack([ring[:, 0] * k, (ring[:, 1] - h / 2) * k + h / 2], 1)
    n = len(m.blocks)
    extrude(m, PAINT, face(0.995), 0, 0.004, frame=FRONT(-1), at=(0, 0, -half + 0.006), bevel=0.002, step=0.02, inner=0.018, tag="box")
    lid = Mesh()
    extrude(lid, PAINT, face(1.035) + (0, 0.002), -0.010, 0.0035, bevel=0.003, step=0.02, inner=0.018, tag="box")
    # A pressed ring and the pull at the top.
    q = face(0.80)
    tube(lid, PAINT, np.concatenate([np.concatenate([q, np.full((len(q), 1), 0.0035)], 1), [[*q[0], 0.0035]]]), 0.0028, 6, 1.0, up=(0, 0, 1), caps=False, tag="box")
    box(lid, PAINT, (0.030, 0.022, 0.014), (0, h - 0.012, 0.010), 0.004, 1.0, cells=0.01, tag="box")
    lid.each(lambda b: b["c"].__setitem__((slice(None), slice(0, 3)), paint(b["p"] + (0, 0, half))))
    m.merge(lid, matrix(rotation((1, 0, 0), ajar), (0, 0, half + 0.004)))
    for b in m.blocks[n:n + 4]:
        b["c"][:, :3] = paint(b["p"])
    # The flag on its pivot.
    s = 1
    pivot = np.array([s * (w + 0.006), h * 0.58, half * 0.45])
    red = np.array([0.42, 0.035, 0.022])
    turn = rotation((1, 0, 0), -90 if flag else 0)
    part = Mesh()
    extrude(part, PAINT, [(-0.010, -0.012), (0.010, -0.012), (0.010, 0.12), (0.052, 0.12), (0.052, 0.175), (-0.010, 0.175)], 0, 0.0018, frame=SIDE(1), bevel=0.0005, c=red, step=0.02, inner=0.02, tag="flag")
    m.merge(part, matrix(rotation((1, 0, 0), 0 if flag else 88), pivot))
    lathe(m, RUST, [(0.007, -0.004), (0.007, 0.004), (0.0005, 0.005)], 8, pivot, (1, 0, 0), tag="flag")
    peel(m, "box", RUST, bare, rusty(seed, 0.6))
    if number:
        for y in rows:
            for side in (1, -1):
                letters(m, number, (side * w, y * scale, 0.0 if side > 0 else 0.0), side, 0.045 * scale, ink, width=0.62, weight=0.16, centre=True, lift=0.0012, worn=flaking(seed + 5 + side, 0.16, scale=6.0))
    return m


def post_and_arm(m, rng, height, tone, seed, lean=0.0, reach=0.42):
    """A square post behind, an arm forward with a brace, bolted; the box stands on the arm."""
    plank(m, (lean, -0.45, -0.20), (0, height + 0.10, -0.20), 0.092, 0.092, rng, up=(0, 0, 1), tone=tone, step=0.035, worn=0.007, warp=0.008, splits=1, split=(0.004, 0.02), checks=2, column=0.02, tag="post")
    plank(m, (0, height - 0.045, -0.26), (0, height - 0.045, reach - 0.16), 0.092, 0.088, rng, tone=np.array(tone) * 1.05, step=0.04, worn=0.007, checks=2, column=0.02, tag="arm")
    a, b = np.array([0, height - 0.40, -0.155]), np.array([0, height - 0.095, 0.13])
    plank(m, a, b, 0.040, 0.085, rng, up=(1, 0, 0), tone=np.array(tone) * 0.95, step=0.04, tag="arm")
    for y, z in ((height - 0.03, -0.20), (height - 0.07, -0.20)):
        bolt(m, (0.047, y, z), (1, 0, 0), 0.014, "square", c=(0.6, 0.5, 0.45))
        bolt(m, (-0.047, y, z), (-1, 0, 0), 0.014, "square", c=(0.6, 0.5, 0.45))


def mail(name, seed, kind):
    rng = np.random.default_rng(seed)
    m = Mesh(name)
    if kind == 1:
        post_and_arm(m, rng, 1.06, (0.50, 0.46, 0.41), seed)
        plank(m, (0, 1.075, -0.24), (0, 1.075, 0.25), 0.155, 0.020, rng, tone=(0.45, 0.41, 0.36), step=0.04, tag="arm")
        m.merge(mailbox(seed, ZINC * 1.05, "2140", flag=0, dent=0.010), np.array([0, 1.086, 0.01]))
    elif kind == 2:
        # Neighbours who share a plank.
        for x in (-0.42, 0.46):
            log(m, [(x + rng.normal(0, 0.02), -0.45, 0), (x, 0.5, 0.01), (x + rng.normal(0, 0.01), 1.06, 0)], 0.062, 0.052, rng, sides=16, step=0.06, checks=2, bark=0.15, tone=(0.52, 0.48, 0.43), ends=("none", "saw"), ground=0.0, tag="post")
        plank(m, (-0.78, 1.080, 0), (0.80, 1.092, 0), 0.24, 0.042, rng, tone=(0.55, 0.50, 0.44), step=0.04, warp=0.010, checks=3, worn=0.006, column=0.02, splits=1, split=(0.004, 0.02), tag="arm")
        for x in (-0.42, 0.46):
            for z in (-0.06, 0.05):
                bolt(m, (x + 0.02, 1.110, z), (0, 1, 0), 0.010, "nail", c=(0.5, 0.42, 0.38))
        m.merge(mailbox(seed, (0.085, 0.085, 0.088), "88", flag=1, share=0.10, ink=(0.62, 0.60, 0.55)), matrix(rotation((0, 1, 0), 3), (-0.52, 1.106, 0.02)))
        m.merge(mailbox(seed + 1, (0.62, 0.61, 0.58), "2166", flag=0, ajar=16, share=0.08), matrix(rotation((0, 1, 0), -4), (-0.03, 1.110, 0.01)))
        m.merge(mailbox(seed + 2, ZINC * 0.9, "2170", flag=0, dent=0.022, share=0.12, scale=1.18), matrix(rotation((0, 1, 0), 2), (0.50, 1.114, 0.0)))
    elif kind == 3:
        # On an iron pipe set in an old cream can.
        lathe(m, RUST, [(0.17, -0.06), (0.17, 0.02), (0.168, 0.40), (0.150, 0.46), (0.098, 0.54), (0.095, 0.62), (0.112, 0.645), (0.108, 0.655), (0.085, 0.650), (0.0005, 0.640)], 28, c=(0.95, 0.88, 0.82), hard=(7, 8), tag="can")
        for s in (-1, 1):
            tube(m, RUST, _bent([(s * 0.148, 0.36, 0), (s * 0.215, 0.36, 0), (s * 0.215, 0.47, 0), (s * 0.140, 0.47, 0)], 0.03), 0.008, 7, (0.8, 0.7, 0.62), up=(0, 0, 1), tag="can")
        tube(m, RUST, [(0.012, 0.50, 0), (-0.008, 1.12, 0.01)], 0.024, 12, (0.75, 0.66, 0.60), tag="pipe")
        box(m, RUST, (0.15, 0.008, 0.42), (-0.008, 1.124, 0.01), 0.002, (0.8, 0.7, 0.64), cells=0.05, tag="pipe")
        m.merge(mailbox(seed, (0.36, 0.045, 0.035), "2203", flag=0, share=0.16, dent=0.016, ink=(0.66, 0.63, 0.56)), matrix(rotation((0, 0, 1), -2.5) @ rotation((0, 1, 0), 5), (-0.008, 1.130, 0.01)))
    else:
        # A leaning cedar post, a big box whose door hangs, a tube for the newspaper.
        log(m, [(0.05, -0.5, -0.05), (0.03, 0.4, -0.05), (-0.02, 1.02, -0.045)], 0.085, 0.066, rng, sides=20, step=0.05, checks=3, bark=0.35, knots=1.6, tone=(0.56, 0.50, 0.44), ends=("none", "saw"), ground=0.0, tag="post")
        plank(m, (-0.02, 1.036, -0.33), (-0.02, 1.036, 0.33), 0.19, 0.034, rng, tone=(0.48, 0.43, 0.37), step=0.04, warp=0.006, checks=2, column=0.02, tag="arm")
        m.merge(mailbox(seed, (0.60, 0.59, 0.56), "2212", flag=0, ajar=104, share=0.14, dent=0.030, scale=1.22), matrix(rotation((0, 0, 1), 3.5) @ rotation((0, 1, 0), -6), (-0.02, 1.054, 0.0)))
        a = np.linspace(0, TAU, 25)
        for r, inward in ((0.060, False), (0.0575, True)):
            sec = np.stack([np.stack([0.135 + r * np.cos(a), 0.900 + r * 0.92 * np.sin(a), np.full(25, z)], 1) for z in np.linspace(-0.23, 0.23, 14)])
            loft(m, PAINT, sec, (0.10, 0.17, 0.27) if not inward else (0.03, 0.05, 0.08), close=False, caps=False, flip=inward, tag="tube")
        for z in (-0.23, 0.23):
            tube(m, PAINT, np.stack([0.135 + 0.0588 * np.cos(a), 0.900 + 0.0541 * np.sin(a), np.full(25, z)], 1), 0.0022, 5, (0.10, 0.17, 0.27), up=(0, 0, 1), caps=False, tag="tube")
        extrude(m, PAINT, np.stack([0.057 * np.cos(a[:-1]), 0.053 * np.sin(a[:-1])], 1), 0, 0.002, frame=FRONT(1), at=(0.135, 0.900, -0.20), bevel=0.0, c=(0.03, 0.05, 0.08), step=0.02, tag="tube")
        box(m, RUST, (0.10, 0.028, 0.004), (0.055, 0.945, -0.05), 0.001, (0.8, 0.7, 0.6), tag="tube")
    settle_dust(m, seed, 0.35, 0.30)
    # A little heap of earth at the foot.
    collar(m, rng, 0.0 if kind != 2 else None, 0.10 if kind != 3 else 0.20, z=-0.20 if kind == 1 else 0.0)
    m.bake_ao(cell=0.012, reach=0.25, strength=0.7, floor=0.3)
    write_glb(os.path.join(OUT, name + ".glb"), m)


def collar(m, rng, x, r, wide=0.20, high=0.035, z=0.0):
    """Earth heaped where a post goes in."""
    for cx in ((x,) if x is not None else (-0.42, 0.46)):
        a, t = np.linspace(0, TAU, 25), np.linspace(0, 1, 7)
        A, T = np.meshgrid(a, t, indexing="ij")
        q = r * 0.45 + (r * 0.55 + wide) * T
        p = np.stack([cx + q * np.cos(A), high * (1 - T) ** 1.6 - 0.018 * T, z + q * np.sin(A)], -1).reshape(-1, 3)
        p[:, 1] += 0.010 * noise(p, (14, 1, 14), int(rng.integers(999)), 3) * (1 - T.ravel())
        f = grid_faces(25, 7)
        n = normals_of(p, f)
        if n[:, 1].sum() < 0:
            f, n = f[:, ::-1], -n
        m.add("W_Rural_Soil", p, f, n, p[:, [0, 2]] / 2.0, np.array([0.80, 0.74, 0.66]) * (1 + 0.15 * noise(p, (9, 9, 9), 3, 2))[:, None], tag="soil")


# ---- water for the cattle ----------------------------------------------------------------------------------------------------------------

def stock_tank(name="stock_tank", seed=1011):
    """A round galvanised tank, 2.4 m across: ribbed wall, rolled rim, green water, a float valve, trodden mud."""
    rng = np.random.default_rng(seed)
    m = Mesh(name)
    R, H = 1.215, 0.61
    ys = np.sort(np.concatenate([np.linspace(-0.02, H, 34), [0.185, 0.20, 0.215, 0.385, 0.40, 0.415]]))
    rib = lambda y: 0.016 * (np.exp(-((y - 0.20) / 0.013) ** 2) + np.exp(-((y - 0.40) / 0.013) ** 2)) + 0.004 * (y > 0.57)
    a = np.linspace(0, TAU, 121)
    dents = [(rng.uniform(0, TAU), rng.uniform(0.15, 0.5), rng.uniform(0.05, 0.14), rng.uniform(0.012, 0.035)) for _ in range(9)]

    def place(sign):
        def f(A, Y):
            d = sum(h * np.exp(-(((((A - b + np.pi) % TAU) - np.pi) * R) ** 2 + (Y - c) ** 2) / w ** 2) for b, c, w, h in dents)
            r = R + rib(Y) - d + 0.006 * np.sin(3 * A + 0.5) - (0.0022 if sign < 0 else 0)
            return np.stack([r * np.cos(A), Y, r * np.sin(A)], -1)
        return f
    bare = flaking(seed, 0.06, lambda p: 0.9 * (1 - smooth(0.02, 0.10, p[:, 1])) + 0.4 * smooth(0.55, 0.60, p[:, 1]), 1.6)
    run = stain(bare, 0.30, 7)

    def zinc(p):
        f = noise(p, (2.2, 1.6, 2.2), seed + 1, 3)
        g = noise(p, (17, 13, 17), seed + 2, 2)
        c = ZINC * 0.92 * (1 + 0.10 * f + 0.08 * g)[:, None]
        # White bloom low down and in runs; rust below the scars; green where it slops over.
        c = mix(c, np.array([0.70, 0.70, 0.67]), np.clip(0.55 * smooth(0.0, 0.8, noise(p, (7, 0.8, 7), seed + 3, 3)), 0, 0.7))
        c = mix(c, np.array([0.20, 0.10, 0.055]), 0.75 * run(p))
        return np.clip(c, 0, 1)
    outward = lambda p: p * (1, 0, 1)
    sheet(m, PAINT, a, ys, place(1), zinc, "wall", outward)
    sheet(m, PAINT, a, ys[ys > 0.40], place(-1), lambda p: zinc(p) * np.where((p[:, 1] < 0.545)[:, None], np.array([0.36, 0.40, 0.25]), 0.8), "inside", lambda p: -outward(p))
    ring = np.stack([(R + 0.004) * np.cos(a), np.full(121, H + 0.008), (R + 0.004) * np.sin(a)], 1)
    tube(m, PAINT, ring, 0.0145, 9, zinc(ring), caps=False, tag="rim")
    # The seam with its rivets.
    q = np.linspace(0.04, 0.57, 15)
    for d in (-0.02, 0.02):
        p = place(1)(np.full(15, 0.9 + d), q)
        rivets(m, p, (np.cos(0.9), 0, np.sin(0.9)), 0.013, ZINC * 0.8)
    peel(m, "wall", RUST, bare, rusty(seed, 0.75))
    # Water: still, dark, scum gathered on the lee side.
    t = np.linspace(0, 1, 26)
    T, A = np.meshgrid(t, a, indexing="ij")
    p = np.stack([(R - 0.004) * T * np.cos(A), np.full(T.shape, 0.530), (R - 0.004) * T * np.sin(A)], -1).reshape(-1, 3)
    p[:, 1] += 0.0012 * noise(p, (4, 1, 4), seed + 4, 2)
    f = grid_faces(26, 121)
    n = normals_of(p, f)
    if n[:, 1].sum() < 0:
        f, n = f[:, ::-1], -n
    m.add("W_Rural_Glass", p, f, n, None, np.array([0.020, 0.027, 0.016]), tag="water")
    scum = lambda q: noise(q, (3.0, 1, 3.0), seed + 5, 4, 0.6) + 0.9 * smooth(0.55, 1.2, q[:, 0] * 0.8 + q[:, 2] * 0.6) + 0.5 * smooth(1.05, 1.21, np.hypot(q[:, 0], q[:, 2])) - 0.95
    peel(m, "water", PAINT, scum, lambda q: np.array([0.125, 0.165, 0.050]) * (1 + 0.4 * noise(q, (22, 1, 22), seed + 6, 3))[:, None])
    # Supply: a pipe out of the ground, a cage over the float.
    b = 2.4
    d, t_ = np.array([np.cos(b), 0, np.sin(b)]), np.array([-np.sin(b), 0, np.cos(b)])
    tube(m, RUST, _bent([d * (R + 0.10) + (0, -0.2, 0), d * (R + 0.10) + (0, 0.76, 0), d * (R - 0.22) + (0, 0.76, 0), d * (R - 0.22) + (0, 0.60, 0)], 0.05), 0.017, 10, (0.75, 0.68, 0.62), up=t_, tag="pipe")
    box(m, PAINT, (0.09, 0.07, 0.09), d * (R - 0.22) + (0, 0.60, 0), 0.012, (0.40, 0.29, 0.10), tag="valve")
    tube(m, RUST, [d * (R - 0.22) + (0, 0.585, 0), d * (R - 0.46) + t_ * 0.10 + (0, 0.540, 0)], 0.004, 6, (0.9, 0.8, 0.7), tag="valve")
    lathe(m, PAINT, [(0.0005, -0.075), (0.045, -0.062), (0.075, -0.02), (0.078, 0.02), (0.05, 0.062), (0.0005, 0.075)], 20, d * (R - 0.52) + t_ * 0.12 + (0, 0.545, 0), c=(0.50, 0.16, 0.045), tag="valve")
    plank(m, d * (R + 0.16) - t_ * 0.36 + (0, H + 0.045, 0), d * (R + 0.16) + t_ * 0.36 + (0, H + 0.045, 0) - d * 0.0, 0.14, 0.036, rng, tone=(0.52, 0.47, 0.41), step=0.05, checks=2, tag="board")
    for s in (-1, 1):
        plank(m, d * (R + 0.17) + t_ * 0.30 * s + (0, -0.25, 0), d * (R + 0.17) + t_ * 0.30 * s + (0, H + 0.025, 0), 0.085, 0.085, rng, up=d, tone=(0.46, 0.41, 0.36), step=0.05, tag="board")
    # Mud and stones trodden round it.
    a2, t2 = np.linspace(0, TAU, 145), np.linspace(0, 1, 19)
    A, T = np.meshgrid(a2, t2, indexing="ij")
    wide = 0.75 + 0.20 * noise(np.stack([np.cos(A.ravel()), np.sin(A.ravel()), 0 * A.ravel()], 1), 1.3, seed + 7, 2).reshape(A.shape)
    r = R - 0.03 + wide * T
    p = np.stack([r * np.cos(A), 0.060 * (1 - T) ** 1.4 - 0.040 * smooth(0.55, 1.0, T), r * np.sin(A)], -1).reshape(-1, 3)
    prints = noise(p, (6.5, 1, 6.5), seed + 8, 2)
    p[:, 1] += (0.012 * noise(p, (11, 1, 11), seed + 9, 3) - 0.022 * smooth(0.35, 0.7, prints)) * (1 - smooth(0.7, 1.0, T.ravel()))
    f = grid_faces(145, 19)
    n = normals_of(p, f)
    if n[:, 1].sum() < 0:
        f, n = f[:, ::-1], -n
    wet = np.clip(0.75 - T.ravel() + 0.3 * noise(p, (2, 1, 2), seed + 10, 2), 0, 1)[:, None]
    m.add("W_Rural_Soil", p, f, n, p[:, [0, 2]] / 2.0, mix(np.array([0.92, 0.85, 0.76]), np.array([0.42, 0.36, 0.30]), wet), tag="mud")
    k = 90
    b, q = rng.uniform(0, TAU, k), R + 0.05 + rng.random(k) ** 1.2 * 0.75
    at = np.stack([q * np.cos(b), 0.020 * np.ones(k) - 0.03 * (q - R), q * np.sin(b)], 1)
    stones(m, at, rng.uniform(0.02, 0.075, k), rng, np.array([0.62, 0.55, 0.46]) * rng.uniform(0.6, 1.2, (k, 1)), points=16, soften=0.55, squash=(1, 0.6, 0.85), tag="stones", shapes=14)
    settle_dust(m, seed, 0.40, 0.10, 0.25, skip=("inside", "water", "water_bare"))
    m.bake_ao(cell=0.018, reach=0.35, strength=0.7, floor=0.3, only=(PAINT, RUST, WOOD, "W_Rural_Soil", "W_Rural_Stone"))
    write_glb(os.path.join(OUT, name + ".glb"), m)


# ---- gates -------------------------------------------------------------------------------------------------------------------------------

def gateposts(m, rng, seed, tone=(0.54, 0.49, 0.43)):
    for x, h in ((0.02, 1.72), (2.93, 1.62)):
        log(m, [(x + rng.normal(0, 0.01), -0.55, 0), (x, 0.7, rng.normal(0, 0.015)), (x + rng.normal(0, 0.02), h, rng.normal(0, 0.02))], 0.120, 0.103, rng, sides=24, step=0.045, checks=4, knots=1.2, tone=np.array(tone) * rng.uniform(0.92, 1.1), bark=0.10, ends=("none", "saw"), ground=0.0, tag="post")
        collar(m, rng, x, 0.13)


def gate_wood(name="gate_wood", seed=1021):
    """Five boards, uprights and a brace, hung on strap hinges; it has sagged towards its latch."""
    rng = np.random.default_rng(seed)
    m = Mesh(name)
    gateposts(m, rng, seed)
    x0, x1 = 0.20, 2.78
    sag = lambda x: -0.035 * (x - x0) / (x1 - x0)
    front, back = 0.036, -0.036
    for k, (y, w) in enumerate(((0.24, 0.145), (0.46, 0.14), (0.68, 0.14), (0.91, 0.14), (1.17, 0.145))):
        t = np.array([(0.55, 0.51, 0.45), (0.46, 0.42, 0.37), (0.60, 0.56, 0.50), (0.50, 0.45, 0.39), (0.56, 0.52, 0.47)][k]) * rng.uniform(0.9, 1.1)
        a, b = x0 - rng.uniform(0, 0.02), x1 + rng.uniform(-0.01, 0.03)
        plank(m, (a, y + sag(a), 0), (b, y + sag(b), 0), 0.024, w, rng, up=(0, 1, 0), tone=t, step=0.04, warp=0.007, worn=0.004, checks=2, streak=0.28, tag="board")
    for x, w in ((x0 + 0.07, 0.12), ((x0 + x1) / 2, 0.11), (x1 - 0.07, 0.12)):
        for z in (0.026, -0.026):
            plank(m, (x, 0.15 + sag(x), z), (x, 1.27 + sag(x), z), w, 0.026, rng, up=(0, 0, 1 if z > 0 else -1), tone=np.array([0.50, 0.46, 0.40]) * rng.uniform(0.9, 1.1), step=0.05, checks=1, tag="board")
            for y in (0.24, 0.46, 0.68, 0.91, 1.17):
                for d in (-0.028, 0.028):
                    bolt(m, (x + d, y + sag(x) + rng.normal(0, 0.012), z + np.sign(z) * 0.0135), (0, 0, np.sign(z)), 0.0085, "nail", c=(0.55, 0.45, 0.40))
    plank(m, (x0 + 0.13, 0.20, -0.027), ((x0 + x1) / 2 - 0.05, 1.16, -0.027), 0.10, 0.024, rng, up=(0, 0, -1), tone=(0.47, 0.43, 0.37), step=0.05, checks=2, tag="board")
    plank(m, ((x0 + x1) / 2 + 0.05, 0.20, -0.027), (x1 - 0.13, 1.14, -0.027), 0.10, 0.024, rng, up=(0, 0, -1), tone=(0.53, 0.48, 0.42), step=0.05, checks=2, tag="board")
    for y in (0.46, 1.17):
        # Strap hinges on their hooks.
        box(m, RUST, (0.52, 0.042, 0.007), (x0 + 0.22, y + sag(0.4), 0.0435), 0.002, (0.62, 0.55, 0.50), cells=0.04, tag="iron")
        tube(m, RUST, [(x0 - 0.045, y - 0.035, 0.040), (x0 - 0.045, y + 0.045, 0.040)], 0.013, 9, (0.62, 0.55, 0.50), tag="iron")
        tube(m, RUST, [(0.04, y - 0.05, 0.035), (x0 - 0.045, y - 0.05, 0.040), (x0 - 0.045, y + 0.06, 0.040)], 0.009, 8, (0.55, 0.48, 0.44), tag="iron")
        for x in (x0 + 0.05, x0 + 0.18, x0 + 0.38):
            bolt(m, (x, y + sag(x), 0.047), (0, 0, 1), 0.012, "square", c=(0.6, 0.52, 0.47))
    chain(m, [(x1 - 0.04, 1.03, 0.05), (x1 + 0.03, 0.97, 0.10), (2.93, 1.00, 0.125), (3.045, 1.03, 0.05), (3.04, 1.03, -0.06), (2.93, 1.02, -0.125), (x1 + 0.02, 1.02, -0.07)])
    settle_dust(m, seed, 0.30, 0.12)
    m.bake_ao(cell=0.014, reach=0.3, strength=0.75, floor=0.28)
    write_glb(os.path.join(OUT, name + ".glb"), m)


def chain(m, points, link=0.036, r=0.0035):
    path = curve(points, step=link * 0.72)
    for i in range(len(path) - 1):
        c, t = (path[i] + path[i + 1]) / 2, unit(path[i + 1] - path[i])
        s = unit(np.cross(t, (0, 1, 0.01) if abs(t[1]) < 0.9 else (1, 0, 0)))
        u = np.cross(t, s)
        side = s if i % 2 else u
        a = np.linspace(0, TAU, 13)
        ring = c + np.cos(a)[:, None] * t * link * 0.5 + np.sin(a)[:, None] * side * link * 0.30
        tube(m, RUST, ring, r, 5, (0.62, 0.54, 0.49), up=np.cross(t, side), caps=False, tag="chain")


def gate_steel(name="gate_steel", seed=1022, fallen=False):
    """A tubular farm gate, its green paint chalked and scraped, bent where something has leant on it. fallen: off its upper hinge, the far end on the ground, and nobody has shut it since."""
    rng = np.random.default_rng(seed)
    m = Mesh(name)
    gateposts(m, rng, seed, (0.46, 0.41, 0.36))
    first = len(m.blocks)
    x0, x1 = 0.19, 2.79
    bend = lambda x, y: 0.055 * np.exp(-(((x - 1.9) / 0.5) ** 2 + ((y - 0.95) / 0.35) ** 2)) + 0.010 * np.sin(x * 2)
    green = np.array([0.095, 0.150, 0.085])

    def bar(points, r):
        p = np.asarray(points, float)
        p = p + np.stack([0 * p[:, 0], -0.02 * (p[:, 0] - x0) / (x1 - x0), bend(p[:, 0], p[:, 1])], 1)
        n = len(m.blocks)
        tube(m, PAINT, p, r, 12, green, caps=True, tag="bar")
        for b in m.blocks[n:]:
            f = noise(b["p"], (9, 7, 9), seed, 3)
            b["c"][:, :3] = np.clip(mix(green, green * 0.7 + np.array([0.13, 0.13, 0.115]), np.clip(0.45 + 0.7 * f, 0, 1)), 0, 1)
    lo, hi = 0.20, 1.27
    frame = _bent([(x0, lo, 0), (x0, hi, 0), (x1, hi, 0), (x1, lo, 0), (x0, lo, 0)], 0.10, 6)
    fine = np.concatenate([np.linspace(a, b, max(2, int(np.linalg.norm(b - a) / 0.06) + 1))[:-1] for a, b in zip(frame[:-1], frame[1:])] + [frame[-1:]])
    bar(fine, 0.0215)
    for y in (0.40, 0.60, 0.82, 1.04):
        bar(np.stack([np.linspace(x0, x1, 44), np.full(44, y), np.zeros(44)], 1), 0.0165)
    for x in (0.85, 1.5, 2.15):
        bar(np.stack([np.full(18, x), np.linspace(lo, hi, 18), np.zeros(18)], 1), 0.0165)
    bare = flaking(seed + 2, 0.13, None, 2.6)
    peel(m, "bar", RUST, bare, rusty(seed, 0.7))
    if fallen:
        leaf = Mesh()
        leaf.blocks, m.blocks = m.blocks[first:], m.blocks[:first]
        turn, pin = rotation((0, 1, 0), 38.0) @ rotation((1, 0, 0), -11.0) @ rotation((0, 0, 1), -4.6), np.array([x0, 0.42, 0.0])
        m.merge(leaf.moved(matrix(turn, pin - turn @ pin)))
    for y in (0.42, 1.12):
        if fallen and y > 1.0:                     # the pin of the hinge that let go, still in its post
            tube(m, RUST, [(0.06, y - 0.05, 0.01), (0.17, y - 0.07, 0.02), (0.18, y + 0.02, 0.025)], 0.010, 8, (0.55, 0.48, 0.44), tag="iron")
            continue
        lathe(m, RUST, [(0.030, -0.04), (0.030, 0.04)], 12, (x0, y, 0.005), c=(0.6, 0.52, 0.47), tag="iron")
        tube(m, RUST, [(0.06, y - 0.05, 0.01), (x0, y - 0.05, 0.012), (x0, y + 0.06, 0.012)], 0.010, 8, (0.55, 0.48, 0.44), tag="iron")
    if fallen:
        chain(m, [(2.93, 1.02, 0.112), (2.86, 1.00, 0.10), (2.815, 0.90, 0.03), (2.81, 0.70, 0.02), (2.812, 0.52, 0.02)])
    else:
        chain(m, [(x1 - 0.02, 0.96, 0.03), (x1 + 0.05, 0.90, 0.09), (2.93, 0.94, 0.120), (3.045, 0.97, 0.04), (3.04, 0.98, -0.06), (2.93, 0.97, -0.120), (x1 + 0.02, 0.96, -0.04)])
    settle_dust(m, seed, 0.28, 0.10)
    m.bake_ao(cell=0.014, reach=0.25, strength=0.7, floor=0.3)
    write_glb(os.path.join(OUT, name + ".glb"), m)


def cattle_guard(name="cattle_guard", seed=1031):
    """Old rails laid across a pit in the farm road, timber sills, wings of pipe at both sides."""
    rng = np.random.default_rng(seed)
    m = Mesh(name)
    X, Z = 1.90, 1.05
    # Pit: dark earth walls and floor.
    for s in (-1, 1):
        sheet(m, "W_Rural_Soil", np.linspace(-X, X, 24), np.linspace(-0.45, 0.0, 6), lambda U, V: np.stack([U, V, np.full(U.shape, s * (Z - 0.02))], -1), (0.45, 0.40, 0.34), "pit", (0, 0, -s))
        sheet(m, "W_Rural_Soil", np.linspace(-Z, Z, 14), np.linspace(-0.45, 0.0, 6), lambda U, V: np.stack([np.full(U.shape, s * (X - 0.02)), V, U], -1), (0.45, 0.40, 0.34), "pit", (-s, 0, 0))
    p_ = lambda U, V: np.stack([U, -0.42 + 0.05 * noise(np.stack([U, 0 * U, V], -1).reshape(-1, 3), 2.5, seed, 3).reshape(U.shape), V], -1)
    sheet(m, "W_Rural_Soil", np.linspace(-X, X, 40), np.linspace(-Z, Z, 22), p_, (0.40, 0.35, 0.29), "pit", (0, 1, 0))
    # Timbers under and along the edges.
    for s in (-1, 1):
        plank(m, (-X - 0.18, -0.115, s * (Z + 0.06)), (X + 0.18, -0.115, s * (Z + 0.06)), 0.23, 0.25, rng, tone=(0.33, 0.27, 0.215), step=0.05, warp=0.006, worn=0.018, ragged=0.012, splits=4, split=(0.007, 0.03), checks=3, column=0.03, tag="sill")
    for x in (-1.45, -0.5, 0.5, 1.45):
        plank(m, (x, -0.235, -Z), (x, -0.235, Z), 0.20, 0.20, rng, tone=(0.28, 0.225, 0.18), step=0.08, worn=0.012, tag="sill")
    # Ten worn rails, polished where wheels run.
    for k, z in enumerate(np.linspace(-0.87, 0.87, 10)):
        x = np.linspace(-X - 0.03, X + 0.03, 70)
        sag = 0.010 * np.exp(-((np.abs(x) - 0.85) / 0.35) ** 2) * rng.uniform(0.3, 1.5)
        path = np.stack([x, -0.035 - sag, np.full(70, z) + 0.004 * np.sin(x * 2 + k)], 1)
        n = len(m.blocks)
        tube(m, RUST, path, 0.052, 16, 1.0, up=(0, 0, 1), tag="rail")
        for b in m.blocks[n:]:
            q = b["p"]
            f = noise(q, (5, 9, 9), seed + k, 3)
            b["c"][:, :3] = mix(np.array([0.50, 0.44, 0.40]), np.array([0.92, 0.80, 0.70]), np.clip(0.5 + 0.7 * f, 0, 1))
        polished = lambda p: 0.030 * np.clip(1 - (np.abs(np.abs(p[:, 0]) - 0.85) / 0.42) ** 2, 0, 1) - (0.017 - p[:, 1]) + 0.012 * noise(p, (6, 1, 20), seed + 50, 3) - 0.012
        peel(m, "rail", STEEL, polished, lambda p: np.array([0.62, 0.60, 0.57]) * (1 + 0.2 * noise(p, (9, 1, 30), seed + 51, 2))[:, None])
        m.blocks[-1]["tag"] = "rail_done"
        for b in m.blocks[n:]:
            b["tag"] = "rail_done"
    # Wings: a leaning triangle of pipe at each side, a stout post by it.
    white = np.array([0.62, 0.61, 0.57])
    for s in (-1, 1):
        x = s * (X + 0.13)
        n = len(m.blocks)
        for path in ([(x, -0.1, -0.95), (x + s * 0.30, 1.15, -0.55), (x + s * 0.30, 1.15, 0.55), (x, -0.1, 0.95)], [(x + s * 0.10, 0.36, -0.80), (x + s * 0.10, 0.36, 0.80)], [(x + s * 0.20, 0.76, -0.67), (x + s * 0.20, 0.76, 0.67)]):
            tube(m, PAINT, _bent(path, 0.06) if len(path) > 2 else np.linspace(path[0], path[1], 12), 0.024, 12, white, tag="wing")
        for z in (-0.95, 0.95):
            log(m, [(s * (X + 0.42), -0.5, z), (s * (X + 0.42), 0.6, z * 1.01), (s * (X + 0.43), 1.40, z)], 0.095, 0.082, rng, sides=20, step=0.06, checks=3, tone=(0.50, 0.45, 0.39), bark=0.1, ends=("none", "saw"), ground=0.0, tag="post")
    m.each(lambda b: b["c"].__setitem__((slice(None), slice(0, 3)), b["c"][:, :3] * (1 + 0.08 * noise(b["p"], (6, 6, 6), seed, 2))[:, None]), (PAINT,))
    peel(m, "wing", RUST, flaking(seed + 3, 0.14, None, 2.4), rusty(seed, 0.75))
    settle_dust(m, seed, 0.35, 0.20, skip=("rail_done",))
    m.bake_ao(cell=0.018, reach=0.45, strength=0.9, floor=0.10, ground=False)
    write_glb(os.path.join(OUT, name + ".glb"), m)


# ---- irrigation --------------------------------------------------------------------------------------------------------------------------

ALU = np.array([0.56, 0.57, 0.575])


def alu(seed):
    def c(p):
        f = noise(p, (1.6, 9, 9), seed, 3)
        g = noise(p, (0.7, 3, 3), seed + 1, 2)
        return np.clip(ALU * (1 + 0.12 * f)[:, None] * (1 - 0.28 * smooth(0.1, 0.7, g))[:, None], 0, 1)
    return c


def pipe(m, a, b, r, seed, bow=0.0, open_=True, coupling=True, sides=16):
    """One irrigation pipe between a and b with its coupling at b."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    t = np.linspace(0, 1, 40)[:, None]
    p = a + (b - a) * t + np.array([0, 1, 0]) * bow * np.sin(np.pi * t)
    d = unit(b - a)
    n = len(m.blocks)
    tube(m, PAINT, p, r, sides, ALU, caps=False, tag="pipe")
    for q in m.blocks[n:]:
        q["c"][:, :3] = alu(seed)(q["p"])
    for end, s in ((a, -1), (b, 1)):
        e = end
        lathe(m, PAINT, [(r, 0), (r - 0.003, 0.001), (r - 0.0035, -0.09), (0.0005, -0.092)], sides, e, d * s, c=(0.030, 0.028, 0.025), hard=(1, 2), tag="hole")
    if coupling:
        lathe(m, PAINT, [(r + 0.002, -0.17), (r + 0.007, -0.165), (r + 0.007, -0.11), (r + 0.014, -0.10), (r + 0.014, -0.02), (r + 0.010, 0.0), (r - 0.002, 0.001)], sides, b, d, c=ALU * 0.82, hard=(2, 3, 5), tag="coupling")
        side = unit(np.cross(d, (0, 1, 0)))
        tube(m, RUST, _bent([b - d * 0.06 + side * (r + 0.016), b + d * 0.05 + side * (r + 0.022), b + d * 0.05 + side * (r + 0.002)], 0.012), 0.005, 6, (0.8, 0.7, 0.62), tag="hook")


def sprinkler(m, at, height, seed, weight=False):
    """A riser with an impact sprinkler."""
    x, y, z = at
    tube(m, PAINT, [(x, y, z), (x, y + height, z)], 0.0125, 10, ALU * 0.9, tag="riser")
    brass = (0.30, 0.215, 0.085)
    lathe(m, PAINT, [(0.018, 0), (0.018, 0.02), (0.013, 0.024), (0.013, 0.060), (0.0005, 0.062)], 8, (x, y + height - 0.01, z), c=brass, hard=(1,), tag="head")
    tube(m, PAINT, [(x - 0.01, y + height + 0.035, z), (x + 0.055, y + height + 0.062, z)], [0.011, 0.007], 9, brass, tag="head")
    tube(m, PAINT, _bent([(x, y + height + 0.05, z - 0.016), (x, y + height + 0.115, z - 0.016), (x, y + height + 0.115, z + 0.016), (x, y + height + 0.05, z + 0.016)], 0.01), 0.0042, 6, brass, tag="head")
    box(m, PAINT, (0.095, 0.010, 0.006), (x - 0.005, y + height + 0.080, z), 0.002, brass, tag="head")
    box(m, PAINT, (0.016, 0.022, 0.014), (x - 0.050, y + height + 0.080, z), 0.003, brass, tag="head")


def pipe_line(name="pipe_line", seed=1041):
    """One length of hand-moved pipe lying in the field, its sprinkler up; laid end to end they make a line."""
    m = Mesh(name)
    r = 0.0508
    pipe(m, (-4.57, r + 0.012, 0), (4.57, r + 0.020, 0), r, seed, bow=0.012)
    sprinkler(m, (4.42, r * 2 + 0.018, 0), 0.62, seed)
    lathe(m, PAINT, [(0.030, 0), (0.026, 0.03), (0.018, 0.035), (0.0005, 0.036)], 12, (4.42, r * 2 + 0.008, 0), c=ALU * 0.8, tag="riser")
    box(m, PAINT, (0.055, 0.006, 0.30), (4.42, 0.012, 0), 0.002, ALU * 0.75, cells=0.03, tag="foot")
    settle_dust(m, seed, 0.42, 0.10, 0.10, skip=("hole",))
    m.bake_ao(cell=0.012, reach=0.12, strength=0.6, floor=0.35)
    write_glb(os.path.join(OUT, name + ".glb"), m)


def pipe_stack(name="pipe_stack", seed=1042):
    rng = np.random.default_rng(seed)
    m = Mesh(name)
    r = 0.0508
    for x in (-2.9, 2.6):
        plank(m, (x, 0.055, -0.55), (x + 0.04, 0.055, 0.55), 0.115, 0.10, rng, tone=(0.47, 0.42, 0.36), step=0.06, checks=2, tag="board")
    y = 0.105 + r
    for layer, n in enumerate((8, 7, 5)):
        for k in range(n):
            z = (k - (n - 1) / 2) * r * 2.10 + rng.normal(0, 0.004)
            off, turn = rng.normal(0, 0.16), rng.normal(0, 0.006)
            s = rng.choice([-1, 1])
            pipe(m, (-4.57 * s + off, y + rng.normal(0, 0.003), z - 4.5 * turn), (4.57 * s + off, y + rng.normal(0, 0.003), z + 4.5 * turn), r, seed + layer * 10 + k, bow=-0.008, sides=14)
        y += r * 1.80
    # A few risers bundled on top.
    for k in range(6):
        z = rng.uniform(-0.18, 0.18)
        tube(m, PAINT, [(-0.9 + rng.normal(0, 0.1), y - 0.02 + 0.012 * k * 0.4, z), (-0.2 + rng.normal(0, 0.1), y - 0.02 + 0.012 * k * 0.4, z + rng.normal(0, 0.05))], 0.0125, 8, ALU * rng.uniform(0.7, 1.0), tag="riser")
    settle_dust(m, seed, 0.30, 0.22, 0.25, skip=("hole",))
    m.bake_ao(cell=0.016, reach=0.25, strength=0.8, floor=0.25)
    write_glb(os.path.join(OUT, name + ".glb"), m)


def wheel_line(name="wheel_line", seed=1043):
    """12.2 m of side-roll sprinkler: the pipe is the axle, a spoked steel wheel 1.5 m high in the middle, a sprinkler that rights itself."""
    rng = np.random.default_rng(seed)
    m = Mesh(name)
    R, r, x0 = 0.76, 0.0635, 6.10
    y = R - 0.01
    x = np.linspace(-x0, x0, 60)
    path = np.stack([x, y - 0.045 * (np.abs(x) / x0) ** 2, 0 * x], 1)
    n = len(m.blocks)
    tube(m, PAINT, path, r, 18, ALU, up=(0, 0, 1), caps=False, tag="pipe")
    for q in m.blocks[n:]:
        q["c"][:, :3] = alu(seed)(q["p"])
    for s in (-1, 1):
        lathe(m, PAINT, [(r + 0.004, -0.09), (r + 0.030, -0.075), (r + 0.030, 0.0), (0.0005, 0.0)], 16, path[0 if s < 0 else -1], (s, 0, 0), c=ALU * 0.75, hard=(1, 2), tag="coupling")
        for k in range(4):
            b = TAU * k / 4 + 0.4
            tube(m, RUST, [path[0 if s < 0 else -1] + np.array([-s * 0.06, (r + 0.020) * np.cos(b), (r + 0.020) * np.sin(b)]), path[0 if s < 0 else -1] + np.array([s * 0.012, (r + 0.020) * np.cos(b), (r + 0.020) * np.sin(b)])], 0.007, 6, (0.8, 0.7, 0.6), tag="hook")
    spoked(m, 0.0, y, R, 0.115, 10, ZINC * 0.95, seed, lugs=20, hub=r + 0.022)
    sx = 1.9
    lathe(m, PAINT, [(r + 0.018, -0.04), (r + 0.018, 0.04)], 14, (sx, y - 0.005, 0), (1, 0, 0), c=ALU * 0.7, tag="coupling")
    sprinkler(m, (sx, y + r + 0.005, 0), 0.16, seed)
    tube(m, PAINT, [(sx, y - r, 0), (sx, y - r - 0.10, 0)], 0.010, 8, ALU * 0.8, tag="riser")
    lathe(m, PAINT, [(0.03, 0), (0.035, 0.02), (0.035, 0.07), (0.0005, 0.08)], 12, (sx, y - r - 0.17, 0), c=(0.16, 0.15, 0.14), tag="riser")
    settle_dust(m, seed, 0.45, 0.08, 0.20)
    m.bake_ao(cell=0.018, reach=0.2, strength=0.6, floor=0.35)
    write_glb(os.path.join(OUT, name + ".glb"), m)


def spoked(m, x, y, R, width, spokes, colour, seed, lugs=0, hub=0.05, material=PAINT, z=0.0, rod=0.0065, rim=0.004, cross=True):
    """A steel wheel round the x axis: a flat band, two crossed sets of rods, cleats."""
    a = np.linspace(0, TAU, 73)
    prof = [(R - rim, -width / 2), (R - rim, width / 2), (R, width / 2), (R, -width / 2)]
    sec = np.stack([np.stack([np.full(73, x + w), y + q * np.cos(a), z + q * np.sin(a)], 1) for q, w in prof], 1)
    loft(m, material, sec, colour, close=True, caps=False, hard="all", flip=True, tag="rim")
    for s in (-1, 1):
        for k in range(spokes):
            b = TAU * (k + (0.25 if s > 0 else -0.25)) / spokes
            c = b + (0.10 if cross else 0) * s
            tube(m, material, [(x + s * (width * 0.5 + 0.055), y + hub * np.cos(c), z + hub * np.sin(c)), (x + s * width * 0.18, y + (R - rim) * np.cos(b), z + (R - rim) * np.sin(b))], rod, 7, np.asarray(colour) * 0.92, tag="spoke")
        lathe(m, material, [(hub * 0.8, -0.012), (hub + 0.018, -0.012), (hub + 0.018, 0.012), (hub * 0.8, 0.012)], 18, (x + s * (width * 0.5 + 0.055), y, z), (s, 0, 0), c=np.asarray(colour) * 0.8, hard=(1, 2), tag="hub")
    for k in range(lugs):
        b = TAU * k / lugs
        r = rotation((1, 0, 0), np.degrees(b))
        box(m, material, (width * 0.9, 0.028, 0.006), np.array([x, y, z]) + r @ np.array([0, R + 0.012, 0]), 0.001, np.asarray(colour) * 0.9, matrix=r, tag="lug")


# ---- a pile of posts, a rake ----------------------------------------------------------------------------------------------------------------

def post_pile(name="post_pile", seed=1051):
    """Old posts pulled up and thrown together, a few rails, a roll of rusty wire on top."""
    rng = np.random.default_rng(seed)
    m = Mesh(name)
    y = 0.0
    kinds = [(0.56, 0.51, 0.45), (0.46, 0.41, 0.35), (0.63, 0.58, 0.51), (0.40, 0.34, 0.28), (0.52, 0.45, 0.36)]
    for layer, n in enumerate((8, 7, 5, 3)):
        for k in range(n):
            r = rng.uniform(0.062, 0.088)
            z = (k - (n - 1) / 2) * 0.168 + rng.normal(0, 0.014)
            half = rng.uniform(0.95, 1.20)
            turn = np.radians(rng.normal(0, 3.0 + 2.2 * layer))
            off = rng.normal(0, 0.10)
            h = y + r * 0.92 + rng.normal(0, 0.006)
            d = np.array([np.cos(turn), rng.normal(0, 0.012), np.sin(turn)])
            c = np.array([off, h, z])
            log(m, [c - d * half, c + (0, rng.normal(0, 0.006), rng.normal(0, 0.012)), c + d * half], r, r * rng.uniform(0.78, 0.95), rng, sides=16, step=0.055, checks=2, knots=1.3, tone=np.array(kinds[rng.integers(5)]) * rng.uniform(0.88, 1.12), bark=0.25 * (rng.random() < 0.4),
                ends=("chop" if rng.random() < 0.55 else "saw", "saw" if rng.random() < 0.8 else "broken"), tag="post")
            # The part that stood in the earth is still dark.
            for b in m.blocks[-3:]:
                if b["tag"] in ("post", "bark"):
                    t = (b["p"] - c) @ d / half
                    b["c"][:, :3] *= mix(np.ones(3), np.array([0.58, 0.50, 0.43]), (1 - smooth(-0.62, -0.42, t)) * 0.9)
        y += 0.118
    for k in range(3):
        z = 0.80 + 0.10 * k
        log(m, [(-1.9 + rng.normal(0, 0.1), 0.05, z + rng.normal(0, 0.03)), (0, 0.055 + 0.02 * k, z), (2.0 + rng.normal(0, 0.1), 0.05, z + rng.normal(0, 0.05))], 0.055, 0.042, rng, sides=13, step=0.08, checks=2, bark=0.2, tone=np.array(kinds[k]) * 1.05, tag="post")
    a = np.linspace(0, TAU, 41)
    for k in range(16):
        w, R = rng.uniform(-0.055, 0.055), rng.uniform(0.155, 0.215)
        t = rng.normal(0, 0.10, 2)
        p = np.stack([R * np.cos(a), w + R * (t[0] * np.cos(a) + t[1] * np.sin(a)) * 0.6, R * np.sin(a) * rng.uniform(0.92, 1.05)], 1)
        c = np.array([0.25, y + 0.095, 0.02])
        p = p @ rotation((1, 0, 0), 9).T + c
        tube(m, RUST, p, 0.0024, 5, np.array([0.85, 0.72, 0.62]) * rng.uniform(0.75, 1.1), caps=False, tag="wire")
        for b in rng.uniform(0, TAU, 5):
            i = int(b / TAU * 40)
            tube(m, RUST, [p[i] + rng.normal(0, 0.010, 3), p[i] + rng.normal(0, 0.010, 3)], 0.0016, 4, (0.8, 0.68, 0.6), tag="wire")
    settle_dust(m, seed, 0.40, 0.10, 0.25)
    m.bake_ao(cell=0.016, reach=0.35, strength=0.85, floor=0.18)
    write_glb(os.path.join(OUT, name + ".glb"), m)


def hay_rake(name="hay_rake", seed=1052):
    """A horse-drawn dump rake that stayed where it was last used: two tall wheels, a row of curved teeth, the seat over them."""
    rng = np.random.default_rng(seed)
    m = Mesh(name)
    R, half = 0.68, 1.55
    iron = np.array([0.82, 0.74, 0.68])
    for s in (-1, 1):
        spoked(m, s * half, R - 0.05, R, 0.062, 12, iron, seed + s, hub=0.055, material=RUST, rod=0.0085, rim=0.010)
        tube(m, RUST, [(s * (half - 0.16), R - 0.05, 0), (s * (half + 0.13), R - 0.05, 0)], 0.026, 12, iron * 0.9, tag="axle")
    # Frame: an angle iron across, the shafts' stubs, a rail over the teeth.
    box(m, RUST, (2 * half - 0.25, 0.055, 0.010), (0, R - 0.02, 0.03), 0.002, iron, cells=0.06, tag="frame")
    box(m, RUST, (2 * half - 0.25, 0.010, 0.055), (0, R + 0.01, 0.005), 0.002, iron, cells=0.06, tag="frame")
    tube(m, RUST, [(-half + 0.2, R + 0.20, -0.16), (half - 0.2, R + 0.20, -0.16)], 0.013, 9, iron * 0.95, tag="frame")
    for x in (-1.1, 0, 1.1):
        tube(m, RUST, _bent([(x, R - 0.02, 0.03), (x, R + 0.10, -0.02), (x, R + 0.21, -0.16)], 0.03), 0.012, 7, iron * 0.9, tag="frame")
    for x in np.linspace(-half + 0.22, half - 0.22, 25):
        # A tooth: from the bar back over and down in a long hook to the ground.
        bent = rng.normal(0, 0.02, 2)
        lift = 0.0 if rng.random() < 0.85 else rng.uniform(0.05, 0.22)
        a = np.radians(np.linspace(65, 262, 20))
        q = np.stack([np.full(20, x) + bent[0] * np.linspace(0, 1, 20) ** 2, 0.415 + 0.40 * np.sin(a) + lift * np.linspace(0, 1, 20) ** 2, -0.20 + 0.52 * np.cos(a) * 0.95 + bent[1] * np.linspace(0, 1, 20) ** 2], 1)
        q[:, 1] = np.maximum(q[:, 1], 0.012)
        q = np.concatenate([[(x, R + 0.02, 0.02)], q[1:]])
        tube(m, RUST, curve(q, count=26), 0.0062, 6, iron * rng.uniform(0.8, 1.08), tag="tooth")
    # Seat on its spring, foot board, the lever, the pole.
    tube(m, RUST, curve([(0, R + 0.02, 0.05), (0, R + 0.10, -0.10), (0, R + 0.26, -0.34), (0, R + 0.34, -0.50)], count=14), 0.024, 8, iron, squash=0.35, tag="frame")
    u, v = np.meshgrid(np.linspace(0, 1, 9), np.linspace(0, TAU, 33), indexing="ij")
    r = u * (0.205 + 0.020 * np.cos(2 * v))
    dish = lambda d: np.stack([r * np.cos(v), 0.10 * u ** 2.4 * (0.75 - 0.45 * np.sin(v)) + d, r * np.sin(v)], -1) + (0, R + 0.35, -0.53)
    from rural_lib import grid_faces as gf
    for d, sign in ((0.0, 1), (-0.004, -1)):
        p = dish(d).reshape(-1, 3)
        f = gf(9, 33)
        n = normals_of(p, f)
        if n[:, 1].sum() * sign < 0:
            f, n = f[:, ::-1], -n
        m.add(RUST, p, f, n, p[:, [0, 2]] / 0.6, iron, tag="seat")
    tube(m, RUST, _bent([(0.34, R, 0.0), (0.36, R + 0.62, -0.20), (0.33, R + 0.70, -0.22)], 0.04), 0.013, 8, iron, tag="frame")
    plank(m, (-0.42, R - 0.26, 0.44), (0.42, R - 0.26, 0.44), 0.16, 0.034, rng, tone=(0.46, 0.41, 0.35), step=0.05, checks=2, tag="board")
    for s in (-1, 1):
        tube(m, RUST, [(s * 0.32, R - 0.02, 0.03), (s * 0.32, R - 0.24, 0.44)], 0.011, 7, iron, tag="frame")
        plank(m, (s * 0.38, R - 0.03, 0.00), (s * 0.30, 0.10, 2.35), 0.060, 0.075, rng, tone=(0.50, 0.45, 0.39), step=0.06, warp=0.012, checks=2, ragged=0.004, tag="board")
    plank(m, (-0.42, R - 0.20, 0.62), (0.42, R - 0.20, 0.62), 0.075, 0.055, rng, tone=(0.44, 0.39, 0.33), step=0.06, tag="board")
    for b in m.blocks:
        if b["m"] == RUST:
            f = noise(b["p"], (6, 6, 6), seed + 5, 3)
            b["c"][:, :3] = np.clip(b["c"][:, :3] * mix(np.array([0.72, 0.62, 0.56]), np.array([1.1, 1.05, 0.98]), np.clip(0.5 + 0.7 * f, 0, 1)), 0, 1)
    settle_dust(m, seed, 0.35, 0.10, 0.20)
    m.bake_ao(cell=0.018, reach=0.25, strength=0.6, floor=0.3)
    write_glb(os.path.join(OUT, name + ".glb"), m)


def ranch_board(name, seed, title):
    """The beam over a ranch's drive, its name on a board that hangs from it by chains: letters once painted white. x across the drive, whose middle on the ground is the origin; the face looks towards +z. The posts are
    ranch_post, 2.9 m to either side (rural_wayside.py)."""
    from PIL import Image, ImageDraw, ImageFont
    rng = np.random.default_rng(seed)
    m = Mesh(name)
    log(m, [(-3.55, 4.60, 0.0), (-1.2, 4.66, 0.015), (1.3, 4.67, -0.01), (3.48, 4.59, 0.0)], 0.125, 0.108, rng, sides=24, step=0.05, checks=5, knots=1.3, tone=(0.60, 0.59, 0.57), bark=0.06, ends=("saw", "saw"), tag="beam")
    wide, high, y0 = 2.70, 0.50, 3.92
    for k in range(2):                              # two planks edge to edge, battens behind
        plank(m, (-wide / 2, y0 + (k - 0.5) * high / 2, 0), (wide / 2 + rng.uniform(-0.02, 0.02), y0 + (k - 0.5) * high / 2, 0), 0.040, high / 2 - 0.004, rng, tone=(0.52, 0.47, 0.41), step=0.05, warp=0.006, worn=0.006, checks=3, ragged=0.008, streak=0.3, tag="board")
    for x in (-0.95, 0.95):
        plank(m, (x, y0 - high / 2 + 0.02, -0.034), (x, y0 + high / 2 - 0.02, -0.034), 0.026, 0.09, rng, tone=(0.50, 0.46, 0.41), step=0.06, tag="board")
        chain(m, [(x, 4.555, 0.0), (x + 0.004, 4.36, 0.004), (x, y0 + high / 2 - 0.01, 0.0)])
        for y in (y0 - 0.12, y0 + 0.12):
            bolt(m, (x, y, 0.021), (0, 0, 1), 0.018, "square", c=(0.7, 0.62, 0.58))
    # The letters: cells of four millimetres of paint, chipped where the grain has lifted.
    cell = 0.004
    font = ImageFont.truetype(os.path.join(os.path.dirname(ROOT), "Steel", "_src", "font", "Overpass[wght].ttf"), 240)
    font.set_variation_by_axes([760])
    box_ = font.getbbox(title)
    tall = font.getbbox("H")
    room = Image.new("L", (int(font.getlength(title) + 34 * len(title)) + 40, 420), 0)
    pen, x = ImageDraw.Draw(room), 20.0
    for letter in title:
        pen.text((x, 80), letter, font=font, fill=255)
        x += font.getlength(letter) + 34
    room = room.crop(room.getbbox())
    scale = min(0.235 / (tall[3] - tall[1]), (wide - 0.30) / room.width)
    room = np.asarray(room.resize((round(room.width * scale / cell), round(room.height * scale / cell)), Image.LANCZOS), float) / 255
    rows, columns = room.shape
    u, v = np.meshgrid((np.arange(columns + 1) - columns / 2) * cell, (rows / 2 - np.arange(rows + 1)) * cell + y0)
    p = np.stack([u, v, np.full_like(u, 0.0225)], -1).reshape(-1, 3)
    centre = np.stack([(u[:-1, :-1] + u[1:, 1:]) / 2, (v[:-1, :-1] + v[1:, 1:]) / 2], -1).reshape(-1, 2)
    worn = noise(centre, (6.0, 60.0), seed, 3) + 0.7 * noise(centre, (50.0, 90.0), seed + 1, 2)
    kept = (room.reshape(-1) > 0.5) & (worn < 0.55) & (np.abs(centre[:, 1] - y0) > 0.006)
    i = np.flatnonzero(kept)
    corner = i // columns * (columns + 1) + i % columns
    faces = np.concatenate([np.stack([corner, corner + columns + 1, corner + 1], 1), np.stack([corner + 1, corner + columns + 1, corner + columns + 2], 1)])
    used, back = np.unique(faces, return_inverse=True)
    paint = np.array([0.60, 0.585, 0.53]) * (1 + 0.16 * noise(p[used], (4, 30, 1), seed + 2, 2))[:, None]
    m.add(PAINT, p[used], back.reshape(-1, 3), np.tile([0, 0, 1.0], (len(used), 1)), p[used][:, :2], np.clip(paint, 0, 1), tag="letters")
    m.bake_ao(cell=0.02, reach=0.25, strength=0.6, floor=0.4)
    write_glb(os.path.join(OUT, name + ".glb"), m)


def ranch_post(name="ranch_post", seed=1063):
    """A peeled trunk set deep, notched for the beam, stones wedged round its foot."""
    rng = np.random.default_rng(seed)
    m = Mesh(name)
    log(m, [(0, -0.7, 0), (0.01, 1.2, 0.012), (-0.008, 3.0, -0.008), (0, 4.53, 0)], 0.165, 0.128, rng, sides=28, step=0.05, checks=6, knots=1.3, tone=(0.55, 0.50, 0.44), bark=0.10, ends=("none", "saw"), ground=0.0, tag="post")
    collar(m, rng, 0.0, 0.18, wide=0.30, high=0.05)
    m.bake_ao(cell=0.02, reach=0.3, strength=0.65, floor=0.35)
    write_glb(os.path.join(OUT, name + ".glb"), m)


THINGS = {
    "mailbox_1": lambda n: mail(n, 1001, 1), "mailbox_2": lambda n: mail(n, 1002, 2), "mailbox_3": lambda n: mail(n, 1005, 3), "mailbox_4": lambda n: mail(n, 1006, 4),
    "stock_tank": stock_tank, "gate_wood": gate_wood, "gate_steel": gate_steel, "gate_steel_fallen": lambda n: gate_steel(n, 1023, True), "cattle_guard": cattle_guard, "pipe_line": pipe_line, "pipe_stack": pipe_stack, "wheel_line": wheel_line,
    "post_pile": post_pile, "hay_rake": hay_rake, "ranch_board_1": lambda n: ranch_board(n, 1061, "LAZY 33"), "ranch_board_2": lambda n: ranch_board(n, 1062, "TWO CREEK"), "ranch_post": ranch_post,
}

if __name__ == "__main__":
    print("small things")
    for name, make in THINGS.items():
        if len(sys.argv) < 2 or name in sys.argv[1:]:
            make(name)
