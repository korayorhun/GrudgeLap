"""What somebody left: Import/World/Rural/small/left_*.glb, and where it lies. python rural_left.py [name ...] makes the meshes, place.py calls lay() for their tables (World/Scatter/small_left_*.f32, which
built.py sets like the other small things).

Photographs of ranch country are full of things nobody put there to be looked at; the game had none, and what it had stood in rows (blind test, 0.98). Each kind lies once or twice in the whole valley, where a
person would have left it: a bucket at the tank, a lath by the surveyors' line, chairs where one watches the loop. What is higher than a car's bumper stands behind a fence or is solid (SOLID).
Origins on the ground, y up."""
import json
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rural_cars import PAINT, RUST, WOOD, flaking, rusty, stain
from rural_lib import ROOT, TAU, Mesh, blades, box, curve, grid_faces, lathe, lin, log, matrix, mix, noise, normals_of, peel, plank, rotation, sheet, smooth, stones, tube, unit, write_glb

OUT = os.path.join(ROOT, "small")
SOIL, STONE = "W_Rural_Soil", "W_Rural_Stone"
ZINC = np.array([0.50, 0.51, 0.515])
SILVER, BROWN, DARK = np.array([0.60, 0.60, 0.60]), np.array([0.47, 0.42, 0.36]), np.array([0.34, 0.325, 0.31])


def palette():
    with open(os.path.join(ROOT, "textures", "plants_palette.json"), encoding="utf-8") as f:
        return {k: v["v"] for k, v in json.load(f)["rows"].items()}


ROWS = palette()


# ---- earth and what grows in it --------------------------------------------------------------------------------------------------

def earth(m, radii, height, tone, seed, sides=145, rings=16, tag="earth"):
    """A skin of soil between two outlines: radii(a) -> inner and outer radius, height(a, t, p) with t from 0 inside to 1 outside; tone(p, t) -> colours."""
    a, t = np.linspace(0, TAU, sides), np.linspace(0, 1, rings)
    A, T = np.meshgrid(a, t, indexing="ij")
    r0, r1 = radii(A)
    r = r0 + (r1 - r0) * T
    p = np.stack([r * np.cos(A), 0 * A, r * np.sin(A)], -1).reshape(-1, 3)
    p[:, 1] = height(A.ravel(), T.ravel(), p)
    f = grid_faces(sides, rings)
    n = normals_of(p, f)
    if n[:, 1].sum() < 0:
        f, n = f[:, ::-1], -n
    n = n.reshape(sides, rings, 3)
    n[0] = n[-1] = unit(n[0] + n[-1])
    m.add(SOIL, p, f, n.reshape(-1, 3), p[:, [0, 2]] / 2.0, np.clip(tone(p, T.ravel()), 0, 1), tag=tag)


def tuft(m, rng, x, z, count, spread, tall, y=0.0, green=0.5, width=(0.002, 0.0045)):
    """A tuft of grass with last year's in it."""
    a, d = rng.uniform(0, TAU, count), spread * np.sqrt(rng.random(count))
    h = tall * rng.uniform(0.35, 1.1, count)
    f = np.linspace(0, 1, 7)
    lean, bend = rng.uniform(0, TAU, count), rng.uniform(0.1, 0.8, count)
    q = np.empty((count, 7, 3))
    q[..., 0] = x + (d * np.cos(a))[:, None] + (np.cos(lean) * bend * h)[:, None] * f ** 2
    q[..., 2] = z + (d * np.sin(a))[:, None] + (np.sin(lean) * bend * h)[:, None] * f ** 2
    q[..., 1] = y - 0.02 + h[:, None] * (f - 0.18 * bend[:, None] * f ** 3)
    row = np.where(rng.random(count) < green, ROWS["grass_green"], ROWS["grass_dry"])
    blades(m, q, rng.uniform(*width, count), row, rng, tall * 1.1, thin=0.85, ao=0.45 + 0.55 * f[None] * np.ones((count, 1)), tag="tuft")


def weed(m, rng, x, z, tall, y=0.0, leaves=26):
    """A broad-leaved weed: a rosette and a stalk or two (dock, tumble mustard gone to seed)."""
    f = np.linspace(0, 1, 7)
    a, long = rng.uniform(0, TAU, leaves), tall * rng.uniform(0.25, 0.6, leaves)
    up = rng.uniform(0.15, 0.9, leaves)
    q = np.empty((leaves, 7, 3))
    q[..., 0] = x + (np.cos(a) * long)[:, None] * f
    q[..., 2] = z + (np.sin(a) * long)[:, None] * f
    q[..., 1] = y + long[:, None] * up[:, None] * (f - 0.55 * f ** 2)
    blades(m, q, rng.uniform(0.012, 0.030, leaves), ROWS["weed"], rng, tall, thin=0.6, fold=0.25, ao=0.5 + 0.5 * f[None] * np.ones((leaves, 1)), tag="weed", widths=np.sin(np.pi * np.clip(0.12 + 0.88 * f, 0, 1)) + 0.05)
    k = 60
    b, s = rng.uniform(0, TAU, k), rng.uniform(0.35, 1.0, k)
    lean = rng.normal(0, 0.12, 2)
    root = np.stack([x + lean[0] * tall * s, y + tall * s, z + lean[1] * tall * s], 1)
    out = np.stack([np.cos(b), rng.uniform(0.4, 1.2, k), np.sin(b)], 1) * (tall * rng.uniform(0.05, 0.16, k))[:, None]
    blades(m, root[:, None] + out[:, None] * f[None, :, None], rng.uniform(0.0025, 0.005, k), ROWS["straw_dark"], rng, tall, thin=0.4, tag="weed")
    stalk = np.stack([x + lean[0] * tall * f, y + tall * f, z + lean[1] * tall * f], 1)
    blades(m, stalk[None], np.array([0.006]), ROWS["straw_dark"], rng, tall, thin=0.2, tag="weed")


def pebbles(m, rng, at, sizes, tone=(0.62, 0.56, 0.48)):
    k = len(at)
    stones(m, at, sizes, rng, np.asarray(tone) * rng.uniform(0.6, 1.2, (k, 1)), points=14, soften=0.5, squash=(1, 0.62, 0.85), tag="stones", shapes=12)


def tower_earth(name):
    """What fills the kerb round the water tower's leg, and what the wind and the wheels have left against its outer face (steel_tower.py, KERB). The origin on the asphalt."""
    rng = np.random.default_rng(2101)
    m = Mesh(name)
    k = np.array([0.80, 0.725, 0.615])

    def bed(a, t, p):
        swell = 0.085 + 0.045 * noise(p, (0.8, 1, 0.8), 3, 2) + 0.016 * noise(p, (6, 1, 6), 4, 3)
        return swell * (1 - 0.35 * np.exp(-(((a - 0.7 + np.pi) % TAU - np.pi) / 0.16) ** 2)) + 0.012 * (1 - t)
    damp = lambda p: np.exp(-(((np.arctan2(p[:, 2], p[:, 0]) - 0.7 + np.pi) % TAU - np.pi) / 0.22) ** 2)[:, None]
    earth(m, lambda a: (np.full(a.shape, 1.50), np.full(a.shape, 2.56)), bed,
          lambda p, t: mix(k * (1 + 0.16 * noise(p, (1.7, 1, 1.7), 5, 3))[:, None], np.array([0.40, 0.36, 0.28]), 0.75 * damp(p)), 6)
    # Outside: dust and chippings in the corner, thicker in the lee, its rim under the asphalt so that it ends raggedly.
    lee = lambda a: 0.5 + 0.5 * np.cos(a - 2.6)
    wide = lambda a: 0.16 + 0.42 * lee(a) * (0.55 + 0.45 * noise(np.stack([np.cos(a.ravel()), np.sin(a.ravel()), 0 * a.ravel()], 1), 3.5, 7, 3).reshape(a.shape))
    earth(m, lambda a: (np.full(a.shape, 2.795), 2.80 + np.clip(wide(a), 0.05, None)), lambda a, t, p: (0.030 + 0.018 * lee(a)) * (1 - t) ** 1.6 - 0.016 * t + 0.008 * noise(p, (7, 1, 7), 8, 3) * (1 - 0.5 * t),
          lambda p, t: np.array([0.64, 0.585, 0.515]) * (1 + 0.14 * noise(p, (5, 1, 5), 9, 3))[:, None], 10, sides=241, rings=9, tag="dust")
    n = 420
    a, r = rng.uniform(0, TAU, n), rng.uniform(1.66, 2.50, n)
    pebbles(m, rng, np.stack([r * np.cos(a), 0.085 + 0.02 * rng.random(n), r * np.sin(a)], 1), rng.uniform(0.012, 0.055, n) * rng.choice([0.7, 1.0, 1.4], n))
    n = 90
    a = 2.6 + rng.normal(0, 1.1, n)
    r = 2.83 + np.abs(rng.normal(0, 0.16, n))
    pebbles(m, rng, np.stack([r * np.cos(a), np.full(n, 0.008), r * np.sin(a)], 1), rng.uniform(0.008, 0.030, n), (0.60, 0.50, 0.42))
    for a, r, count, tall in ((0.35, 2.36, 90, 0.34), (0.78, 2.42, 150, 0.46), (1.05, 2.30, 70, 0.30), (1.9, 1.74, 80, 0.26), (2.35, 2.44, 110, 0.40), (2.62, 2.40, 70, 0.30), (3.5, 1.78, 60, 0.24), (4.1, 2.40, 90, 0.36), (4.35, 2.46, 60, 0.28), (5.75, 2.38, 100, 0.38)):
        tuft(m, rng, r * math.cos(a), r * math.sin(a), count, 0.13, tall, 0.08, 0.62 if 0.2 < a < 1.2 else 0.35)
    for a, r, tall in ((0.60, 2.28, 0.42), (2.10, 2.26, 0.62), (3.05, 2.40, 0.34), (4.75, 1.80, 0.38), (5.5, 2.32, 0.55)):
        weed(m, rng, r * math.cos(a), r * math.sin(a), tall, 0.085)
    for a in (2.2, 2.55, 2.9, 3.3, 5.1):           # in the crack between the kerb and the asphalt
        tuft(m, rng, 2.835 * math.cos(a), 2.835 * math.sin(a), 26, 0.05, 0.16, 0.0, 0.5)
    m.bake_ao(cell=0.03, reach=0.4, strength=0.6, floor=0.35, ground=False)
    write_glb(os.path.join(OUT, name + ".glb"), m)


# ---- things ----------------------------------------------------------------------------------------------------------------------

def soiled(m, seed, low=0.5, reach=0.3, high=0.2, skip=()):
    """Splashed from below, dusty above."""
    scan = {PAINT: 1.0, RUST: np.array([0.36, 0.20, 0.13]), WOOD: np.array([0.50, 0.48, 0.44])}
    for b in m.blocks:
        if b["m"] in scan and b["tag"] not in skip:
            g = noise(b["p"], (9, 6, 9), seed, 3)
            k = np.clip(low * (1 - smooth(0.0, reach, b["p"][:, 1] + 0.25 * g * reach)) + high * smooth(0.6, 0.95, b["n"][:, 1]) * (0.6 + 0.7 * g), 0, 0.85)
            b["c"][:, :3] = mix(b["c"][:, :3], np.clip(np.array([0.40, 0.31, 0.22]) / scan[b["m"]], 0, 1), k * (0.5 if b["m"] == RUST else 1))


def finish(m, name, cell=0.012, reach=0.3):
    m.bake_ao(cell=cell, reach=reach, strength=0.75, floor=0.32)
    write_glb(os.path.join(OUT, name + ".glb"), m)


def bucket(name, seed=2111, plastic=False):
    """A galvanised pail on its side, its bail fallen over; or a white one of five gallons that held paint, upright, rainwater and leaves in it."""
    rng = np.random.default_rng(seed)
    part = Mesh()
    r0, r1, h = (0.133, 0.150, 0.37) if plastic else (0.105, 0.150, 0.265)
    colour = (lambda p: np.array([0.70, 0.69, 0.64]) * (1 - 0.18 * np.clip(noise(p, (9, 6, 9), seed, 3), 0, 1))[:, None]) if plastic else (lambda p: ZINC * 0.85 * (1 + 0.22 * noise(p, (14, 9, 14), seed, 3))[:, None])
    dent = lambda A, Y: 0.016 * np.exp(-(((A - 1.2) * r1) ** 2 + (Y - 0.17) ** 2) / 0.05 ** 2) * (0 if plastic else 1)
    a = np.linspace(0, TAU, 49)
    for s in (1, -1):
        sheet(part, PAINT, a, np.linspace(0.0, h, 16), lambda A, Y: np.stack([(r0 + (r1 - r0) * Y / h - dent(A, Y) - (0 if s > 0 else 0.002)) * np.cos(A), Y, (r0 + (r1 - r0) * Y / h - dent(A, Y) - (0 if s > 0 else 0.002)) * np.sin(A)], -1), colour, "wall",
              (lambda p: p * (1, 0, 1)) if s > 0 else (lambda p: -p * (1, 0, 1)))
    ring = lambda r, y, t: tube(part, PAINT, np.stack([r * np.cos(a), np.full(49, y), r * np.sin(a)], 1), t, 7, colour(np.stack([r * np.cos(a), np.full(49, y), r * np.sin(a)], 1)), caps=False, tag="rim")
    ring(r1 + 0.002, h, 0.005)
    if plastic:
        for y in (0.30, 0.325):
            ring(r1 - 0.004, y, 0.0045)
    lathe(part, PAINT, [(0.0005, 0.012), (r0 - 0.004, 0.012), (r0, 0.004)], 40, c=(0.62, 0.61, 0.58) if plastic else ZINC * 0.6, tag="floor")
    # The bail, down against one side.
    b = np.linspace(0, np.pi, 26)
    drop = np.radians(-62.0 if plastic else 55.0)
    q = np.stack([(r1 + 0.012) * np.cos(b), h - 0.03 + (r1 + 0.03) * np.sin(b) * math.sin(-drop) * -1, (r1 + 0.03) * np.sin(b) * math.cos(drop)], 1)
    q[:, 1] = h - 0.03 - np.abs(q[:, 1] - (h - 0.03))
    q[:, 2] = np.where(np.sin(b) > 0, (r1 + 0.016) * np.sin(b), 0)
    tube(part, RUST, q, 0.0026, 6, (0.8, 0.75, 0.7), tag="bail")
    m = Mesh(name)
    if plastic:
        t = np.linspace(0, 1, 9)
        T, A = np.meshgrid(t, a, indexing="ij")
        p = np.stack([0.137 * T * np.cos(A), np.full(T.shape, 0.21), 0.137 * T * np.sin(A)], -1).reshape(-1, 3)
        f = grid_faces(9, 49)
        n = normals_of(p, f)
        part.add("W_Rural_Glass", p, f if n[:, 1].sum() > 0 else f[:, ::-1], (0, 1.0, 0), None, (0.030, 0.026, 0.016), tag="water")
        m.merge(part.moved(matrix(rotation((1, 0, 0), 4.0), (0, -0.012, 0))))
    else:
        peel(part, "wall", RUST, flaking(seed, 0.16, lambda p: smooth(0.10, 0.0, p[:, 1]) + smooth(h - 0.03, h, p[:, 1])), rusty(seed, 0.8))
        m.merge(part.moved(matrix(rotation((0, 1, 0), 20.0) @ rotation((0, 0, 1), -98.0), (-0.12, r1 - 0.02, 0))))
    soiled(m, seed, 0.6, 0.14, 0.25, skip=("water",))
    finish(m, name, 0.006, 0.15)


def sack(name, seed, colour, stripe, lie):
    """An empty feed sack: flat, crumpled, its mouth open, half blown over itself."""
    rng = np.random.default_rng(seed)
    m = Mesh(name)
    U, V = np.linspace(-0.23, 0.23, 34), np.linspace(-0.41, 0.41, 58)

    def lay(U_, V_, top):
        p = np.stack([U_.ravel(), 0 * U_.ravel(), V_.ravel()], 1)
        ridge = np.abs(noise(p, (6.5, 1, 4.0), seed, 2))
        fine = np.abs(noise(p, (19, 1, 14), seed + 1, 2))
        belly = np.clip(1 - (np.abs(U_.ravel()) / 0.23) ** 3, 0, 1) * np.clip(1 - (np.abs(V_.ravel()) / 0.41) ** 5, 0, 1)
        y = 0.012 + belly * (0.055 * np.clip(noise(p, (2.6, 1, 2.2), seed + 2, 2) + 0.55, 0, 2) + 0.030 * ridge + 0.010 * fine) * (1.0 if top else 0.05)
        # One end has been lifted by the wind and lies folded back.
        fold = smooth(0.20, 0.34, V_.ravel()) * lie
        x = U_.ravel() * (1 - 0.10 * belly) + 0.012 * noise(p, (3, 1, 9), seed + 3, 2)
        z = V_.ravel() - fold * 0.34 * smooth(0.20, 0.41, V_.ravel())
        return np.stack([x, y + fold * (0.085 * np.sin(np.pi * smooth(0.20, 0.41, V_.ravel())) + (0.020 if top else 0.012)), z], 1).reshape(*U_.shape, 3)

    def print_(p):
        k = np.abs(p[:, 2] + 0.03) < 0.15
        c = np.where(k[:, None], np.asarray(stripe), np.asarray(colour)) * (1 + 0.14 * noise(p, (13, 9, 13), seed + 4, 3))[:, None]
        return np.clip(c * np.where((np.abs(p[:, 2] + 0.03) < 0.09) & (np.abs(p[:, 0]) < 0.12), 1.25, 1.0)[:, None], 0, 1)
    for top in (True, False):
        sheet(m, PAINT, U, V, lambda A, B, top=top: lay(A, B, top), print_, "sack", (0, 1, 0) if top else (0, -1, 0))
    soiled(m, seed, 0.35, 0.05, 0.30)
    finish(m, name, 0.006, 0.12)


def tub(name, seed=2131):
    """The mineral for the cattle: half a blue plastic barrel, licked shiny inside, on two boards; trodden bare round it."""
    rng = np.random.default_rng(seed)
    m = Mesh(name)
    a = np.linspace(0, TAU, 73)
    r = lambda Y: 0.285 + 0.012 * np.sin(np.pi * Y / 0.40) + 0.006 * (np.abs(Y - 0.26) < 0.014)
    blue = lambda p: np.array([0.030, 0.085, 0.235]) * (1.1 + 0.35 * noise(p, (5, 3, 5), seed, 3))[:, None] + 0.02
    for s in (1, -1):
        sheet(m, PAINT, a, np.linspace(0.05, 0.43, 24), lambda A, Y, s=s: np.stack([(r(Y) - (0 if s > 0 else 0.006)) * np.cos(A), Y + 0.010 * np.sin(5 * A + 1) * (Y > 0.42), (r(Y) - (0 if s > 0 else 0.006)) * np.sin(A)], -1),
              blue if s > 0 else (lambda p: np.array([0.05, 0.12, 0.27]) * (1 + 0.2 * noise(p, (5, 3, 5), seed, 2))[:, None]), "tub", (lambda p: p * (1, 0, 1)) if s > 0 else (lambda p: -p * (1, 0, 1)))
    t = np.linspace(0, 1, 14)
    T, A = np.meshgrid(t, a, indexing="ij")
    p = np.stack([0.278 * T * np.cos(A), 0.19 + 0.05 * T ** 2, 0.278 * T * np.sin(A)], -1).reshape(-1, 3)
    p[:, 1] += 0.018 * noise(p, (7, 1, 7), seed + 1, 3) - 0.035 * np.exp(-((p[:, 0] - 0.08) ** 2 + p[:, 2] ** 2) / 0.012)
    f = grid_faces(14, 73)
    n = normals_of(p, f)
    f, n = (f, n) if n[:, 1].sum() > 0 else (f[:, ::-1], -n)
    m.add(PAINT, p, f, n, p[:, [0, 2]], np.array([0.42, 0.24, 0.15]) * (1 + 0.18 * noise(p, (11, 1, 11), seed + 2, 3))[:, None], tag="salt")
    for z in (-0.16, 0.17):
        plank(m, (-0.42, 0.018, z), (0.44, 0.022, z + 0.03), 0.14, 0.038, rng, tone=BROWN, checks=2)
    wide = lambda A: 0.95 + 0.30 * noise(np.stack([np.cos(A.ravel()), np.sin(A.ravel()), 0 * A.ravel()], 1), 1.6, seed + 3, 3).reshape(A.shape)
    earth(m, lambda A: (np.full(A.shape, 0.02), wide(A)), lambda a_, t_, p_: 0.026 * (1 - t_) - 0.030 * smooth(0.6, 1, t_) + 0.012 * noise(p_, (8, 1, 8), seed + 4, 3), lambda p_, t_: np.array([0.80, 0.72, 0.62]) * (1 + 0.15 * noise(p_, (4, 1, 4), 5, 3))[:, None], seed, sides=97, rings=12)
    soiled(m, seed, 0.6, 0.25, 0.1, skip=("salt",))
    finish(m, name, 0.012, 0.3)


def corrugated(m, a, b, r, seed, tone, rust, flare=0.0, sides=40, squash=1.0):
    """A length of corrugated steel pipe from a to b, both its faces; flare: how far its end at b opens."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    long = float(np.linalg.norm(b - a))
    t = (b - a) / long
    side = unit(np.cross(t, (0, 1.0, 0)))
    up = np.cross(side, t)
    s = np.linspace(0, long, int(long / 0.017) + 1)
    q = np.linspace(0, TAU, sides + 1)

    def put(sign):
        def f(S, Q):
            wave = 0.0065 * np.sin(TAU * S / 0.068)
            R = r + wave + flare * smooth(long - 0.45, long, S) - (0 if sign > 0 else 0.003)
            R = R * (1 + 0.035 * np.exp(-((S - long + 0.15) / 0.16) ** 2) * np.cos(2 * Q + 0.6))
            return a + t * S[..., None] + side * (R * np.cos(Q))[..., None] + up * (R * squash * np.sin(Q))[..., None]
        return f
    axis = lambda p: a + t * ((p - a) @ t)[:, None]
    for sign in (1, -1):
        sheet(m, PAINT, s, q, put(sign), lambda p: np.asarray(tone) * (1 + 0.16 * noise(p, (4, 4, 4), seed, 3))[:, None] * (1 if sign > 0 else 0.55), "pipe", (lambda p: p - axis(p)) if sign > 0 else (lambda p: axis(p) - p))
    ring = put(1)(np.full(sides + 1, long), q)
    tube(m, PAINT, ring, 0.0035, 5, np.asarray(tone) * 0.9, caps=False, tag="pipe")
    peel(m, "pipe", RUST, flaking(seed, rust, lambda p: smooth(0.05, -0.55 * r, (p - axis(p))[:, 1]) + 0.9 * smooth(0.12, 0.0, np.abs((p - a) @ t - long)), 1.2), rusty(seed, 0.85))


def culvert(name, seed=2141):
    """The end of the pipe under a farm's drive: it looks out of the bank (towards +z), its lip bent by a mower, stones laid round it that have half gone, the ditch's silt before it. It lies 1.6 m into the bank."""
    rng = np.random.default_rng(seed)
    m = Mesh(name)
    corrugated(m, (0.0, 0.10, -1.6), (0.0, 0.07, 0.34), 0.205, seed, ZINC * 0.80, 0.34)
    # The silt it has filled itself with.
    P, Q = np.meshgrid(np.linspace(-0.19, 0.19, 12), np.linspace(-1.1, 1.05, 34), indexing="ij")
    p = np.stack([P.ravel() * (1 + 0.9 * smooth(0.3, 1.0, Q.ravel())), -0.085 + 0.012 * noise(np.stack([P.ravel(), Q.ravel()], 1), 7, seed, 3) - 0.05 * smooth(0.5, 1.05, Q.ravel()) - 0.03 * smooth(0.13, 0.19, np.abs(P.ravel())) * smooth(0.3, 0.5, Q.ravel()), Q.ravel()], 1)
    f = grid_faces(12, 34)
    n = normals_of(p, f)
    f, n = (f, n) if n[:, 1].sum() > 0 else (f[:, ::-1], -n)
    m.add(SOIL, p, f, n, p[:, [0, 2]] / 2.0, np.array([0.72, 0.64, 0.54]) * (1 + 0.2 * noise(p, (6, 1, 6), 3, 3))[:, None], tag="silt")
    a = np.linspace(-0.35, np.pi + 0.35, 13)
    at = np.stack([0.40 * np.cos(a) + rng.normal(0, 0.03, 13), 0.10 + 0.34 * np.sin(a) + rng.normal(0, 0.02, 13), 0.02 + 0.16 * rng.random(13)], 1)
    stones(m, at, rng.uniform(0.17, 0.33, 13), rng, np.array([0.58, 0.55, 0.51]) * rng.uniform(0.75, 1.15, (13, 1)), points=20, soften=0.5, shapes=9, squash=(1, 0.7, 0.8))
    at = np.stack([rng.normal(0, 0.45, 9), np.full(9, -0.08), rng.uniform(0.5, 1.2, 9)], 1)
    stones(m, at, rng.uniform(0.08, 0.20, 9), rng, np.array([0.60, 0.56, 0.50]) * rng.uniform(0.75, 1.15, (9, 1)), points=18, soften=0.5, shapes=9, squash=(1, 0.6, 0.8))
    for x, z, count, tall in ((-0.52, 0.10, 90, 0.42), (0.50, 0.22, 70, 0.36), (0.34, 0.95, 60, 0.30), (-0.05, -0.02, 40, 0.30)):
        tuft(m, rng, x, z, count, 0.12, tall, 0.40 if z < 0 else 0.0, 0.6)
    finish(m, name, 0.014, 0.35)


def old_pipe(name, seed=2146):
    """A length of culvert that was dug out and never fetched: crushed at one end, half sunk."""
    rng = np.random.default_rng(seed)
    m = Mesh(name)
    corrugated(m, (-1.35, 0.215, 0.05), (1.35, 0.180, -0.06), 0.225, seed, ZINC * 0.62, 0.55, squash=0.93)
    for x, z, count, tall in ((-1.2, 0.26, 90, 0.45), (-0.3, 0.27, 60, 0.38), (0.5, -0.25, 80, 0.42), (1.45, 0.05, 70, 0.40), (0.9, 0.28, 50, 0.34)):
        tuft(m, rng, x, z, count, 0.12, tall, 0.0, 0.5)
    soiled(m, seed, 0.5, 0.25, 0.25)
    finish(m, name, 0.014, 0.35)


def stake(name, seed, tone, ribbon, lean):
    """A surveyor's lath with its ribbon, faded, blown to one side; a hub flush with the ground beside it."""
    rng = np.random.default_rng(seed)
    part = Mesh()
    plank(part, (0, -0.10, 0), (0.004, 1.12, 0.003), 0.036, 0.009, rng, up=(0, 0, 1), tone=tone, step=0.05, warp=0.006, worn=0.001, checks=1, splits=0)
    c = lin(ribbon)
    for k in range(2):
        s = np.linspace(0, 1, 22)
        path = np.stack([0.02 + 0.30 * s + 0.02 * np.sin(9 * s + k), 0.98 - 0.02 * k - 0.20 * s ** 1.3 - 0.05 * k * s + 0.02 * np.sin(11 * s + 2 * k), 0.008 + (0.10 - 0.16 * k) * s + 0.02 * np.sin(7 * s)], 1)
        w = np.stack([0 * s, np.cos(5 * s + k), np.sin(5 * s + k)], 1) * 0.013
        p = np.stack([path - w, path + w], 1)
        for sign in (1, -1):
            f = grid_faces(22, 2, flip=sign < 0)
            part.add(PAINT, p.reshape(-1, 3), f, normals_of(p.reshape(-1, 3), f), p.reshape(-1, 3)[:, :2], c * (1.0 - 0.25 * np.repeat(s, 2))[:, None], tag="ribbon")
    a = np.linspace(0, TAU * 2, 30)
    for y in (0.975, 0.985):
        tube(part, PAINT, np.stack([0.021 * np.cos(a), y + 0.012 * a / a[-1], 0.0085 * np.sin(a)], 1), 0.0022, 4, c * 0.9, caps=False, tag="ribbon")
    # What is written on it: the station, in lumberman's crayon.
    for i in range(5):
        y = 0.86 - 0.035 * i
        tube(part, PAINT, [(-0.010 + 0.004 * (i % 2), y, 0.0052), (0.008, y - 0.022 + 0.008 * (i % 3), 0.0052)], 0.0016, 4, (0.05, 0.05, 0.16), tag="ink")
    m = Mesh(name)
    m.merge(part.moved(matrix(rotation((0, 1, 0), 25.0) @ rotation((0, 0, 1), lean))))
    box(m, WOOD, (0.05, 0.10, 0.05), (0.18, -0.02, 0.05), 0.004, np.array([0.9, 0.78, 0.56]), tag="hub")
    tuft(m, rng, 0.03, 0.02, 24, 0.05, 0.18, 0.0, 0.5)
    finish(m, name, 0.006, 0.15)


def pole_down(name, seed=2161):
    """An old power pole beside its line, sawn off when the new one was set: the arm still on it, two of its glasses, a rag of tie wire. Along x, 8.4 m."""
    rng = np.random.default_rng(seed)
    m = Mesh(name)
    log(m, [(-4.2, 0.115, 0.05), (-2.0, 0.125, -0.03), (0.5, 0.120, 0.04), (2.6, 0.135, 0.0), (4.2, 0.150, -0.05)], 0.150, 0.112, rng, sides=26, step=0.05, checks=6, knots=0.5, tone=np.array([0.40, 0.365, 0.33]), ends=("saw", "saw"), ground=0.0, check_depth=0.5, check_width=0.016)
    d = unit((0.10, 0.16, 1.0))
    c = np.array([3.55, 0.255, 0.0])
    plank(m, c - d * 0.55, c + d * 1.35, 0.115, 0.090, rng, up=(1, 0.1, 0), tone=np.array([0.46, 0.43, 0.39]), step=0.06, checks=3, splits=2, ragged=0.01)
    for s, glass in ((1.18, True), (0.70, False), (-0.42, True)):
        p = c + d * s + np.array([0.06, 0.01, 0])
        tube(m, WOOD, [p, p + np.array([0.13, 0.015, 0])], 0.013, 8, BROWN, tag="pin")
        if glass:
            lathe(m, "W_Rural_Glaze", [(0.018, 0.0), (0.046, 0.004), (0.049, 0.018), (0.036, 0.034), (0.040, 0.052), (0.033, 0.075), (0.018, 0.088), (0.0005, 0.092)], 20, p + np.array([0.09, 0.012, 0]), (1.0, 0.1, 0.0), (0.045, 0.085, 0.080), tag="glass")
    for z in (-0.02, 0.05):
        tube(m, RUST, curve([(3.50, 0.26, z), (3.35, 0.30, z + 0.05), (3.0, 0.27, z + 0.12)], count=9), 0.010, 6, (0.8, 0.75, 0.7), tag="brace")
    q = np.linspace(0, 1, 60)
    tube(m, RUST, np.stack([3.6 + 0.8 * q + 0.10 * np.sin(17 * q), 0.05 + 0.18 * np.abs(np.sin(9 * q)) * (1 - q) + 0.01, 1.2 + 0.7 * q + 0.12 * np.cos(15 * q)], 1), 0.0024, 5, (0.62, 0.55, 0.5), caps=False, tag="wire")
    for x, z, count, tall in ((-4.2, 0.16, 90, 0.42), (-3.1, -0.20, 80, 0.40), (-2.1, 0.17, 120, 0.46), (-0.9, -0.15, 70, 0.34), (0.2, 0.18, 110, 0.44), (1.3, 0.17, 80, 0.38), (2.2, -0.17, 110, 0.46), (3.2, 0.2, 60, 0.36), (4.25, -0.1, 80, 0.40)):
        tuft(m, rng, x, z, count, 0.16, tall, 0.0, 0.5)
    finish(m, name, 0.02, 0.4)


def spool(name, seed=2166):
    """What was left of a roll of barbed wire, dropped by the fence it was meant for: a flat rusty coil in the grass."""
    rng = np.random.default_rng(seed)
    m = Mesh(name)
    n = 22 * 44
    a = np.linspace(0, TAU * 22, n)
    r = 0.21 + 0.055 * noise(np.stack([a * 0.27, 0 * a], 1), 1.0, seed, 2)
    q = np.stack([r * np.cos(a), 0.022 + 0.11 * (0.5 + 0.5 * noise(np.stack([a * 0.13, 0 * a + 4], 1), 1.0, seed + 1, 2)) * (0.6 + 0.4 * np.cos(a * 0.5 + 1)), r * np.sin(a)], 1)
    tube(m, RUST, q, 0.0022, 5, (0.62, 0.50, 0.45), caps=False, tag="coil")
    i = np.arange(20, n - 20, 7)
    d = unit(rng.normal(size=(len(i), 3)))
    for j, e in zip(i, d):
        tube(m, RUST, [q[j] - e * 0.012, q[j] + e * 0.012], 0.0013, 4, (0.6, 0.5, 0.45), caps=False, tag="barb")
    s = np.linspace(0, 1, 40)
    tube(m, RUST, np.stack([0.2 + 1.1 * s, 0.03 + 0.10 * np.abs(np.sin(8 * s)) * (1 - s), 0.05 + 0.35 * s + 0.10 * np.sin(10 * s)], 1), 0.0022, 5, (0.62, 0.50, 0.45), caps=False, tag="coil")
    tuft(m, rng, 0.02, 0.03, 90, 0.16, 0.34, 0.0, 0.5)
    tuft(m, rng, -0.22, 0.10, 40, 0.08, 0.26, 0.0, 0.5)
    finish(m, name, 0.008, 0.2)


def chair(name, seed, colour, fallen=False):
    """A folding lawn chair of the sixties: bent aluminium tube, a seat of webbing. It looks along +z."""
    rng = np.random.default_rng(seed)
    part = Mesh()
    alu = np.array([0.62, 0.62, 0.63])
    bar = lambda pts, r=0.0125: tube(part, PAINT, curve(pts, step=0.02), r, 10, alu * (1 + 0.1 * rng.normal()), tag="frame")
    for s in (-1, 1):
        x = 0.27 * s
        bar([(x, 0.012, 0.27), (x, 0.20, 0.16), (x, 0.40, 0.03), (x, 0.60, -0.10)])          # the front leg runs up to the arm's back
        bar([(x, 0.012, -0.30), (x, 0.20, -0.10), (x, 0.40, 0.12), (x, 0.60, 0.22)])         # and the hind one to its front
        bar([(x * 0.93, 0.385, 0.25), (x * 0.93, 0.37, 0.0), (x * 0.93, 0.355, -0.16)])
        bar([(x * 0.93, 0.34, -0.15), (x * 0.93, 0.62, -0.24), (x * 0.93, 0.90, -0.33)])
        plank(part, (x, 0.612, -0.12), (x, 0.612, 0.24), 0.045, 0.016, rng, tone=(0.72, 0.55, 0.36), step=0.06, checks=0)
    for y, z, w in ((0.012, 0.27, 0.27), (0.012, -0.30, 0.27), (0.385, 0.25, 0.25), (0.355, -0.16, 0.25), (0.90, -0.33, 0.25)):
        bar([(-w, y, z), (0, y, z), (w, y, z)])
    c, white = lin(colour), np.array([0.74, 0.73, 0.68])

    def band(p0, p1, wide, tone, dip):
        """A strip of webbing between two bars, slack in the middle."""
        p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
        t = np.linspace(0, 1, 13)
        mid = p0 + (p1 - p0) * t[:, None] - np.array([0, 1.0, 0]) * (dip * 4 * t * (1 - t))[:, None]
        q = np.stack([mid - np.asarray(wide) / 2, mid + np.asarray(wide) / 2], 1).reshape(-1, 3)
        for sign in (1, -1):
            f = grid_faces(13, 2, flip=sign < 0)
            part.add(PAINT, q + (0, 0.0007 * sign, 0), f, normals_of(q, f), q[:, [0, 2]], tone * (1 + 0.06 * rng.normal()), tag="web")
    for i, x in enumerate(np.linspace(-0.20, 0.20, 5)):
        band((x, 0.39, 0.25), (x, 0.36, -0.16), (0.055, 0, 0), c if i % 2 == 0 else white, 0.045)
        band((x, 0.36, -0.17), (x, 0.90, -0.33), (0.055, 0, 0), c if i % 2 == 0 else white, 0.0)
    for i, z in enumerate(np.linspace(0.20, -0.10, 4)):
        band((-0.25, 0.386, z), (0.25, 0.386, z), (0, 0, 0.055), white if i % 2 == 0 else c, 0.040)
    for i, y in enumerate(np.linspace(0.44, 0.84, 5)):
        z = -0.18 - (y - 0.36) * 0.30
        band((-0.25, y, z), (0.25, y, z), (0, 0.055, -0.016), white if i % 2 else c, 0.006)
    m = Mesh(name)
    m.merge(part.moved(matrix(rotation((0, 1, 0), 30.0) @ rotation((1, 0, 0), -97.0), (0, 0.33, 0.2))) if fallen else part)
    finish(m, name, 0.008, 0.2)


def cooler(name, seed=2181):
    """A steel-belted cooler, red once, its lid not quite shut, a bottle beside it."""
    m = Mesh(name)
    red = lambda p: np.array([0.36, 0.030, 0.022]) * (1 + 0.15 * noise(p, (9, 9, 9), seed, 3))[:, None]
    box(m, PAINT, (0.56, 0.30, 0.34), (0, 0.17, 0), 0.022, 1.0, cells=0.04, tag="body")
    for b in m.blocks:
        b["c"][:, :3] = red(b["p"])
    box(m, PAINT, (0.575, 0.075, 0.355), (0.0, 0.365, 0.006), 0.020, (0.72, 0.71, 0.67), matrix=rotation((1, 0, 0), -2.5), cells=0.05, tag="lid")
    for s in (-1, 1):
        tube(m, PAINT, curve([(s * 0.283, 0.25, -0.08), (s * 0.315, 0.235, -0.05), (s * 0.315, 0.235, 0.05), (s * 0.283, 0.25, 0.08)], count=14), 0.006, 7, ZINC, tag="grip")
    box(m, PAINT, (0.05, 0.06, 0.012), (0.0, 0.325, 0.176), 0.004, ZINC, tag="latch")
    lathe(m, "W_Rural_Glaze", [(0.0305, 0.0), (0.0305, 0.12), (0.028, 0.14), (0.0135, 0.19), (0.013, 0.225), (0.0145, 0.228), (0.0005, 0.232)], 18, (0.46, 0.0, 0.12), c=(0.075, 0.030, 0.008), tag="bottle")
    soiled(m, seed, 0.5, 0.12, 0.2, skip=("bottle",))
    finish(m, name, 0.008, 0.2)


def cone(name, seed, down=False):
    """A road crew's cone, bleached, its foot of black rubber scuffed grey."""
    rng = np.random.default_rng(seed)
    part = Mesh()
    colour = lambda p: np.where(((p[:, 1] > 0.36) & (p[:, 1] < 0.50))[:, None], np.array([0.66, 0.65, 0.60]), np.array([0.66, 0.115, 0.018])) * (1 - 0.30 * np.clip(noise(p, (10, 8, 10), seed, 3), 0, 1))[:, None]
    a = np.linspace(0, TAU, 37)
    r = lambda Y: 0.128 - 0.100 * np.clip((Y - 0.03) / 0.68, 0, 1)
    sheet(part, PAINT, a, np.r_[np.linspace(0.03, 0.70, 30), 0.355, 0.365, 0.495, 0.505][np.argsort(np.r_[np.linspace(0.03, 0.70, 30), 0.355, 0.365, 0.495, 0.505])], lambda A, Y: np.stack([r(Y) * np.cos(A), Y, r(Y) * np.sin(A)], -1), colour, "cone", lambda p: p * (1, 0, 1) + (0, 0.02, 0))
    sheet(part, PAINT, a, np.linspace(0.45, 0.70, 6), lambda A, Y: np.stack([(r(Y) - 0.004) * np.cos(A), Y, (r(Y) - 0.004) * np.sin(A)], -1), (0.20, 0.035, 0.008), "inside", lambda p: -p * (1, 0, 1))
    box(part, PAINT, (0.37, 0.032, 0.37), (0, 0.016, 0), 0.012, 1.0, cells=0.04, tag="foot")
    for b in part.blocks:
        if b["tag"] == "foot":
            b["c"][:, :3] = np.array([0.045, 0.043, 0.041]) * (1.4 + 0.8 * noise(b["p"], (12, 12, 12), seed + 1, 3))[:, None]
    m = Mesh(name)
    m.merge(part.moved(matrix(rotation((0, 1, 0), 15.0) @ rotation((0, 0, 1), 81.0), (0.20, 0.185, 0))) if down else part.moved(matrix(rotation((0, 1, 0), 12.0))))
    soiled(m, seed, 0.55, 0.16, 0.2)
    finish(m, name, 0.008, 0.2)


def pallets(name, seed=2196):
    """Three pallets stacked crooked and one stood against them, grey, a slat gone here and there."""
    rng = np.random.default_rng(seed)
    m = Mesh(name)

    def pallet(skip):
        p = Mesh()
        tone = np.array([0.62, 0.59, 0.55]) * rng.uniform(0.85, 1.1)
        for z in (-0.46, 0.0, 0.46):
            plank(p, (-0.60, 0.066, z), (0.60, 0.066, z), 0.038, 0.088, rng, tone=tone * 0.92, step=0.08, checks=1)
        for y, xs in ((0.119, np.linspace(-0.55, 0.55, 7)), (0.012, (-0.55, 0.0, 0.55))):
            for i, x in enumerate(xs):
                if (y > 0.1 and i in skip):
                    continue
                plank(p, (x + rng.normal(0, 0.006), y, -0.505), (x + rng.normal(0, 0.006), y, 0.505), 0.092, 0.018, rng, tone=tone * rng.uniform(0.85, 1.12), step=0.07, checks=1, ragged=0.004)
        return p
    y = 0.0
    for i, (turn, dx, dz, skip) in enumerate(((3.0, 0, 0, ()), (-6.0, 0.03, 0.04, (2,)), (9.0, -0.05, 0.02, (5,)))):
        m.merge(pallet(skip).moved(matrix(rotation((0, 1, 0), turn), (dx, y, dz))))
        y += 0.130
    m.merge(pallet((0, 4)).moved(matrix(rotation((0, 1, 0), -4.0) @ rotation((0, 0, 1), 68.0), (0.86, 0.60, 0.05))))
    for x, z, count in ((-0.66, 0.2, 70), (0.4, 0.60, 80), (1.12, -0.2, 60), (-0.2, -0.58, 60)):
        tuft(m, rng, x, z, count, 0.14, 0.42, 0.0, 0.5)
    finish(m, name, 0.014, 0.35)


def drums(name, seed=2201):
    """Two oil drums, one standing, one that rolled away from it."""
    rng = np.random.default_rng(seed)
    m = Mesh(name)

    def drum(colour, k):
        p = Mesh()
        a = np.linspace(0, TAU, 65)
        ys = np.linspace(0, 0.88, 60)
        rib = lambda Y: 0.0125 * (np.exp(-((Y - 0.295) / 0.014) ** 2) + np.exp(-((Y - 0.585) / 0.014) ** 2))
        dent = lambda A, Y: 0.030 * np.exp(-((((A - 2.0 - k) + np.pi) % TAU - np.pi) * 0.29) ** 2 / 0.012 - (Y - 0.42) ** 2 / 0.02)
        shade = lambda q: lin(colour) * (1 + 0.16 * noise(q, (6, 3, 6), seed + k, 3))[:, None]
        sheet(p, PAINT, a, ys, lambda A, Y: np.stack([(0.286 + rib(Y) - dent(A, Y)) * np.cos(A), Y, (0.286 + rib(Y) - dent(A, Y)) * np.sin(A)], -1), shade, "drum", lambda q: q * (1, 0, 1))
        for y, s in ((0.862, 1), (0.018, -1)):
            lathe(p, PAINT, [(0.282, y), (0.10, y + 0.003 * s), (0.0005, y + 0.003 * s)], 48, c=lin(colour) * 0.8, tag="lid")
            lathe(p, PAINT, [(0.0005, y - 0.002 * s), (0.10, y - 0.002 * s), (0.282, y - 0.001 * s)], 48, c=lin(colour) * 0.6, tag="lid2")
        for y in (0.004, 0.876):
            ring = np.stack([0.288 * np.cos(a), np.full(65, y), 0.288 * np.sin(a)], 1)
            tube(p, PAINT, ring, 0.0065, 7, shade(ring), caps=False, tag="drum")
        lathe(p, RUST, [(0.030, 0.862), (0.030, 0.880), (0.0005, 0.881)], 14, (0.16, 0, 0.05), c=(0.8, 0.7, 0.6), tag="bung")
        gone = flaking(seed + k, 0.24, lambda q: smooth(0.10, 0.0, q[:, 1]) + smooth(0.80, 0.88, q[:, 1]) + np.exp(-((q[:, 1] - 0.295) / 0.02) ** 2) + np.exp(-((q[:, 1] - 0.585) / 0.02) ** 2))
        run = stain(gone, 0.4, 6)
        p.each(lambda b: b["c"].__setitem__((slice(None), slice(0, 3)), mix(b["c"][:, :3], np.array([0.17, 0.085, 0.045]), 0.7 * run(b["p"]))) if b["tag"] == "drum" else None)
        peel(p, "drum", RUST, gone, rusty(seed + k, 0.8))
        return p
    m.merge(drum("#3f6b4e", 0).moved(matrix(rotation((1, 0, 0), 1.5), (0, -0.012, 0))))
    m.merge(drum("#8a3a22", 3).moved(matrix(rotation((0, 1, 0), 34.0) @ rotation((0, 0, 1), 90.0), (1.35, 0.262, 0.42))))
    for x, z, count in ((-0.30, 0.12, 70), (0.24, -0.22, 60), (0.55, 0.75, 70), (1.0, 0.12, 60)):
        tuft(m, rng, x, z, count, 0.12, 0.40, 0.0, 0.5)
    soiled(m, seed, 0.5, 0.22, 0.2)
    finish(m, name, 0.014, 0.35)


def cairn(name, seed=2206):
    """Stones that came up with the plough, thrown on a heap at the field's corner for three generations."""
    rng = np.random.default_rng(seed)
    m = Mesh(name)
    n = 118
    size = np.sort(rng.uniform(0.16, 0.46, n) ** 1.3 * 1.25)[::-1]          # the big ones came first
    at = np.zeros((n, 3))
    for i in range(n):
        # Each rests on those it was thrown on, or half a hand deep in the ground; of six places it rolls to the lowest.
        a, r = rng.uniform(0, TAU, 6), 1.30 * np.sqrt(rng.random(6)) * (1.0 if i < 60 else 0.70)
        x, z = r * np.cos(a) * 1.25, r * np.sin(a)
        reach = 0.42 * (size[i] + size[:i])
        far = np.hypot(at[None, :i, 0] - x[:, None], at[None, :i, 2] - z[:, None])
        y = np.where(far < reach, at[None, :i, 1] + 0.62 * np.sqrt(np.clip(reach ** 2 - far ** 2, 0, None)), 0.0).max(1, initial=0.18 * size[i])
        k = int(np.argmin(y))
        at[i] = x[k], y[k], z[k]
    tone = np.array([0.56, 0.54, 0.51]) * rng.uniform(0.7, 1.2, (n, 1)) * np.array([[1.0, 1.0, 1.0]])
    tone[rng.random(n) < 0.2] *= (1.10, 0.94, 0.80)
    stones(m, at, size, rng, tone, points=26, soften=0.65, squash=(1, 0.68, 0.85), shapes=20)
    n = 34
    a, r = rng.uniform(0, TAU, n), rng.uniform(1.2, 2.3, n)
    stones(m, np.stack([r * np.cos(a) * 1.2, np.full(n, 0.03), r * np.sin(a)], 1), rng.uniform(0.08, 0.26, n), rng, np.array([0.56, 0.54, 0.50]) * rng.uniform(0.75, 1.15, (n, 1)), points=20, soften=0.6, squash=(1, 0.65, 0.85), shapes=12)
    for i in range(16):
        b, q = rng.uniform(0, TAU), rng.uniform(0.7, 1.9)
        tuft(m, rng, q * math.cos(b) * 1.2, q * math.sin(b), int(rng.integers(40, 110)), 0.14, rng.uniform(0.32, 0.56), 0.0, 0.5)
    for b, q in ((0.6, 1.3), (2.4, 1.5), (4.4, 1.2)):
        weed(m, rng, q * math.cos(b) * 1.2, q * math.sin(b), rng.uniform(0.5, 0.75))
    finish(m, name, 0.03, 0.5)


# ---- where it lies ---------------------------------------------------------------------------------------------------------------

# The mesh (without "left_"), x east, z south, degrees turned, metres sunk. Each place has its reason: what somebody did there.
PLACES = (
    ("bucket_1", 325.7, 94.1, 40, 0.02), ("sack_1", 316.3, 96.9, 74, 0.0),                                              # the stock tank by the barn at the start; the sack hangs at the fence's end
    ("drums", 341.2, 104.6, 12, 0.02), ("pallets", 339.9, 98.3, 97, 0.02),                                               # the machine shed, on the side the road sees
    ("pole", 271.2, 80.6, 92, 0.03), ("pole", 459.2, -26.4, 24, 0.03),                                                    # beside poles that were set anew
    ("Way_spool", 270.7, 188.6, 0, 0.0),                                                                                        # by the fence that is being mended; the car that brought it: rural_parked.py
    ("Way_stake_1", 275.9, 189.1, 10, 0.0), ("Way_stake_1", 269.4, 213.6, 75, 0.0), ("Way_stake_2", 262.6, 238.2, 200, 0.0), ("Way_stake_1", 251.9, 262.6, 130, 0.0),      # a surveyor's line along the road to the bridge
    ("Way_cone_1", 239.1, 297.0, 0, 0.0), ("Way_cone_1", 237.6, 299.2, 50, 0.0), ("Way_cone_2", 239.9, 299.9, 210, 0.0),               # behind the county's truck
    ("Way_chair_1", 66.6, 441.6, 84, 0.0), ("Way_chair_3", 66.9, 443.4, 101, 0.0), ("Way_chair_2", 68.9, 440.1, 20, 0.0), ("Way_cooler", 67.2, 442.5, 71, 0.0),             # at the loop's foot, where one watches
    ("bucket_2", 172.3, 505.6, 0, 0.02),                                                                                    # the hut
    ("tub", -131.6, 331.4, 0, 0.0), ("sack_2", -129.9, 333.0, 130, 0.0), ("tub", -246.5, -386.0, 200, 0.0),               # salt for the cattle
    ("culvert", -490.6, 473.5, 135, 0.98), ("pipe", -494.8, 470.4, 118, 0.04),                                              # under the bank of the western bend, and the length that was left over
    ("cattle_guard", -646.35, -67.90, 97.3, -0.05),                                                                         # where the western white house's drive leaves the pasture (rural_bays.py, MORE)
    ("cairn", 181.6, 409.6, 25, 0.05), ("cairn", -561.5, -72.0, 110, 0.05),                                                # what the plough brought up, at a fence
)
# What a car throws over has "Way_" in its name: the game lays such a mesh flat, the way the car went, as it does a road sign (built.py tags it, GlpRoadside.cpp, bSign).
# What is higher than a car's bumper stops it: posts nobody sees (GlpRoadside.cpp, Pole), metres in the mesh's own frame.
SOLID = {"cattle_guard": [(x, z) for x in (-2.3, 2.3) for z in (-1.0, 0.0, 1.0)], "cairn": [(1.3 * math.cos(a), 1.0 * math.sin(a)) for a in np.linspace(0, TAU, 9)[:-1]] + [(0.0, 0.0)], "pallets": [(x, z) for x in (-0.5, 0.2, 0.9) for z in (-0.4, 0.4)], "drums": [(0.0, 0.0), (1.0, 0.3), (1.6, 0.5)],
         "tub": [(0.0, 0.0)], "pole": [(x, 0.0) for x in np.arange(-4.0, 4.1, 1.0)], "pipe": [(x, 0.0) for x in (-1.2, -0.4, 0.4, 1.2)]}
KERB = [(40.0 + 2.64 * math.cos(a), -110.0 + 2.64 * math.sin(a)) for a in np.linspace(0, TAU, 13)[:-1]]                  # the water tower's: a car's wheel is not to roll through it
# The boxes of those who live farther up a lane, in a row with the first: no two at one height, none quite square.
ROW = (("mailbox_4", -1.52, 0.10, -7.0, 0.05), ("mailbox_3", 1.36, -0.07, 11.0, -0.04), ("mailbox_1", 2.02, 0.12, -4.0, 0.03))


# The outbuildings' walls (buildings_places.py: x0, z0, x1, z1 in the piece's own frame, at a bumper's height). A machine shed is open in front.
WALLS = {"machine_shed": (-6.2, -3.7, 6.2, 2.9), "windmill": (-2.0, -2.1, 2.0, 2.1), "grain_bin": (-2.5, -2.6, 2.7, 2.5), "propane_tank": (-1.5, -0.7, 1.5, 0.7), "log_cabin": (-3.5, -2.8, 3.3, 2.8), "woodpile": (-1.7, -0.4, 1.7, 0.4)}


def yards(places, bales, height):
    """The posts that make the outbuildings and the round bales solid, for the simulation knows only the farms' houses and barns: a car drove through a log cabin until 0.98."""
    posts = [(b[0] + 0.65 * math.cos(a), b[2] + 0.65 * math.sin(a)) for b in bales for a in np.linspace(0, TAU, 7)[:-1]]
    for piece in places:
        wall = next((w for name, w in WALLS.items() if piece["file"].startswith(name)), None)
        if wall is None:
            continue
        x0, z0, x1, z1 = wall
        c, s = math.cos(math.radians(piece["yaw_degrees"])), math.sin(math.radians(piece["yaw_degrees"]))
        across, deep = np.linspace(x0, x1, int((x1 - x0) / 0.8) + 2), np.linspace(z0, z1, int((z1 - z0) / 0.8) + 2)
        rim = [(a, z0) for a in across] + [(x, b) for x in (x0, x1) for b in deep[1:]] + ([] if piece["file"].startswith("machine_shed") else [(a, z1) for a in across[1:-1]])
        posts += [(piece["x"] + a * c - b * s, piece["z_south"] + a * s + b * c) for a, b in rim]
    return [(x, height(x, z), z, 0.0, 1.0, 0.0, 0.0, 0.5, 0.5) for x, z in posts]


def lay(thing, small, height):
    """place.py: sets them with its own thing(); returns the rows of the posts that make them solid."""
    posts = [(x, height(x, z), z) for x, z in KERB]
    for name, x, z, yaw, sink in PLACES:
        if name == "culvert":                                                                                             # it lies level, whatever the bank does
            thing("left_culvert", x, z, yaw, sink=height(x, z) - sink, level=True)
        elif name == "cattle_guard":
            thing(name, x, z, yaw, sink=sink, level=True)
        else:
            thing("left_" + name, x, z, yaw, sink=sink)
        c, s = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
        posts += [(px, height(px, pz), pz) for px, pz in ((x + a * c - b * s, z + a * s + b * c) for a, b in SOLID.get(name, ()))]
    thing("post_pile", 268.4, 191.2, 14.0, sink=0.02)                                                                     # the new posts for it
    small.setdefault("left_tower_earth", []).append((40.0, 0.06, -110.0, 40.0, 1.0, 0.0, 0.0, 0.5, 0.5))                 # the skid pad's asphalt lies six centimetres over the origin
    x, _, z, yaw, *_ = small["mailbox_2"][0]
    along, out = (math.cos(math.radians(yaw)), math.sin(math.radians(yaw))), (-math.sin(math.radians(yaw)), math.cos(math.radians(yaw)))
    for name, a, b, turn, sink in ROW:
        thing(name, x + along[0] * a + out[0] * b, z + along[1] * a + out[1] * b, yaw + turn, sink=sink, level=True)
    return [(x, h, z, 0.0, 1.0, 0.0, 0.0, 0.5, 0.5) for x, h, z in posts]


THINGS = {
    "left_tower_earth": tower_earth, "left_bucket_1": bucket, "left_bucket_2": lambda n: bucket(n, 2112, True), "left_sack_1": lambda n: sack(n, 2121, (0.56, 0.52, 0.44), (0.30, 0.055, 0.035), 1.0),
    "left_sack_2": lambda n: sack(n, 2122, (0.60, 0.60, 0.57), (0.045, 0.13, 0.075), 0.0), "left_tub": tub, "left_culvert": culvert, "left_pipe": old_pipe,
    "left_Way_stake_1": lambda n: stake(n, 2151, (1.0, 0.86, 0.62), "#e0527a", 4.0), "left_Way_stake_2": lambda n: stake(n, 2152, (0.86, 0.78, 0.62), "#e07a2a", -11.0), "left_pole": pole_down, "left_Way_spool": spool,
    "left_Way_chair_1": lambda n: chair(n, 2171, "#2f7d57"), "left_Way_chair_2": lambda n: chair(n, 2172, "#b8772e", True), "left_Way_chair_3": lambda n: chair(n, 2173, "#3b6ea3"), "left_Way_cooler": cooler,
    "left_Way_cone_1": lambda n: cone(n, 2186), "left_Way_cone_2": lambda n: cone(n, 2187, True), "left_pallets": pallets, "left_drums": drums, "left_cairn": cairn,
}

if __name__ == "__main__":
    print("what somebody left")
    for name_, make in THINGS.items():
        if len(sys.argv) < 2 or any(w in name_ for w in sys.argv[1:]):
            make(name_)
