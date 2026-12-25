"""The branch line: Import/World/Rural/railway/*.glb. Usage: python rural_railway.py [name ...]

track_1..4: 2.4 m of track each, x across, y up, z along the line (from -1.2 to 1.2), the origin on the ground under its middle; the
rails' top is 0.14 m up, where the game's train rides (game/src/TrainView.cs), 1.435 m between them. Light old rail on timber sleepers
every 0.6 m, in broken stone that is heaped to the sleepers' tops; the stone's foot runs 0.35 m into the ground, so a module may also
be raised by up to 0.25 m. track_3 and track_4 carry a rail joint (left, right).
crossing_1, crossing_2: 2.4 m of the level crossing: planks between and beside rails that lie flush, 0.018 m over the asphalt.
crossbuck: the American crossing sign on its post, its face towards +z, as Crossbuck-RR stands."""
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rural_lib import ROOT, TAU, Mesh, blades, bolt, box, curve, grid_faces, lathe, lin, loft, matrix, mix, noise, normals_of, peel, plank, rotation, smooth, stones, tube, unit, write_glb
from rural_poles import plate

OUT = os.path.join(ROOT, "railway")
LENGTH, TOP, RAIL = 2.4, 0.14, 0.106
CENTRE = 1.435 / 2 + 0.030            # a rail's middle
HEAD = 0.030
SLEEPER_TOP = 0.026
# Half the section of a 65 lb rail: across from the middle, up from the foot.
HALF = np.array([(0.0530, 0.0), (0.0530, 0.0065), (0.0300, 0.0110), (0.0110, 0.0175), (0.0068, 0.0270), (0.0066, 0.0500), (0.0068, 0.0720), (0.0120, 0.0790), (0.0290, 0.0830), (0.0300, 0.0860), (0.0300, 0.0975), (0.0278, 0.1028), (0.0225, 0.1050)])
CROWN = np.array([(-0.0225, 0.1050), (-0.0120, 0.1058), (0.0, 0.1060), (0.0120, 0.1058), (0.0225, 0.1050)])
RUST_DARK, RUST_LIGHT = np.array([0.36, 0.33, 0.31]), np.array([0.62, 0.55, 0.50])


def rails(m, rng, top, gap=(None, None), seed=0):
    """Both rails, rusted but for the band the wheels polish, nearer the gauge side."""
    zs = np.linspace(-LENGTH / 2, LENGTH / 2, 49)
    for i, side in enumerate((-1, 1)):
        ends = [(zs[0], zs[-1])] if gap[i] is None else [(zs[0], gap[i] - 0.003), (gap[i] + 0.003, zs[-1])]
        for a, b in ends:
            z = np.linspace(a, b, max(2, int(round((b - a) / 0.05)) + 1))
            for half in (1, -1):
                sec = np.stack([np.stack([side * CENTRE + half * HALF[:, 0], np.full(len(HALF), top - RAIL) + HALF[:, 1], np.full(len(HALF), q)], 1) for q in z])
                p = sec.reshape(-1, 3)
                f = noise(p, (9, 9, 4), seed + 3, 3)
                c = mix(RUST_DARK, RUST_LIGHT, np.clip(0.5 + 0.7 * f, 0, 1))
                # Grease and brake dust on the inner faces, earth splashed on the foot.
                foot = 1 - smooth(0.0, 0.03, p[:, 1] - (top - RAIL))
                c = c * (1 - 0.25 * (half != side))
                c = mix(c, np.array([0.70, 0.56, 0.45]), 0.45 * foot * np.clip(0.5 + f, 0, 1))
                loft(m, "W_Rural_Rust", sec, c.reshape(len(z), len(HALF), 3), close=False, caps=False, hard=(1, 9), flip=half < 0, tag="rail")
            sec = np.stack([np.stack([side * CENTRE + CROWN[:, 0], np.full(5, top - RAIL) + CROWN[:, 1], np.full(5, q)], 1) for q in z])
            p = sec.reshape(-1, 3)
            # Where the treads run: bright; the shoulders of the head darker, with a wandering edge.
            across = (p[:, 0] - side * CENTRE) * -side
            wander = 0.004 * noise(p * (0, 0, 1), 1.3, seed + 5 + i, 2)
            band = smooth(-0.0245, -0.013, across + wander) * (1 - smooth(0.0195, 0.027, across + wander))
            c = mix(np.array([0.30, 0.22, 0.17]), np.array([1.0, 1.0, 1.0]), band)
            loft(m, "W_Rural_Steel", sec, c.reshape(len(z), 5, 3), close=False, caps=False, flip=True, tag="crown")
            # The web's cut end shows at a joint.
            if len(ends) > 1:
                for q, s in ((a, -1), (b, 1)):
                    ring = np.concatenate([HALF, (HALF * (-1, 1))[::-1]])
                    pts = np.stack([side * CENTRE + ring[:, 0], top - RAIL + ring[:, 1], np.full(len(ring), q)], 1)
                    mid = np.array([[side * CENTRE, top - RAIL + 0.05, q]])
                    k = len(ring)
                    f = np.stack([np.zeros(k, int), 1 + np.arange(k), 1 + (np.arange(k) + 1) % k], 1)
                    if s < 0:
                        f = f[:, ::-1]
                    m.add("W_Rural_Rust", np.concatenate([mid, pts]), f, (0, 0, s), None, 0.25, tag="end")


def joint(m, rng, side, z, top):
    """Two fishplates and four bolts over the rails' gap."""
    for face in (-1, 1):
        x = side * CENTRE + face * 0.0165
        ring = np.array([(-0.0075, 0.013), (0.0085, 0.010), (0.0105, 0.018), (0.0045, 0.030), (0.0045, 0.062), (0.010, 0.073), (0.0095, 0.079), (-0.004, 0.076)])
        zs = np.linspace(z - 0.30, z + 0.30, 13)
        sec = np.stack([np.stack([x + face * ring[:, 0], top - RAIL + ring[:, 1], np.full(8, q)], 1) for q in zs])
        c = RUST_DARK * 0.9 * (1 + 0.3 * noise(sec.reshape(-1, 3), 14, 7, 3))[:, None]
        loft(m, "W_Rural_Rust", sec, c.reshape(13, 8, 3), hard="all", flip=face > 0, tag="fishplate")
        for k, q in enumerate((-0.21, -0.07, 0.07, 0.21)):
            nut = (k + (face > 0)) % 2 == 0
            at = (x + face * 0.0045, top - RAIL + 0.046, z + q)
            if nut:
                bolt(m, at, (face, 0, 0), 0.030, "square", c=(0.42, 0.38, 0.36))
                tube(m, "W_Rural_Rust", [at, (at[0] + face * 0.032, at[1], at[2])], 0.0095, 8, (0.40, 0.36, 0.34), tag="bolt")
            else:
                lathe(m, "W_Rural_Rust", [(0.018, 0), (0.017, 0.008), (0.010, 0.014), (0.0005, 0.0155)], 10, at, (face, 0, 0), c=(0.42, 0.38, 0.36), tag="bolt")


def sleeper(m, rng, z, top, tone, yaw=0.0, length=2.56, splits=6):
    width, thick = rng.uniform(0.215, 0.24), 0.17
    d = np.array([np.cos(np.radians(yaw)), 0, np.sin(np.radians(yaw))])
    x0 = rng.normal(0, 0.015)
    tilt = rng.normal(0, 0.004)
    part = Mesh()
    plank(part, d * (x0 - length / 2) + (0, top - thick / 2 - tilt, z), d * (x0 + length / 2) + (0, top - thick / 2 + tilt, z), width, thick, rng, tone=tone, step=0.032, warp=0.004, worn=0.014,
          ragged=0.018, splits=splits, split=(0.009, 0.035), checks=3, streak=0.30, rough=0.0035, ends_dark=0.1, tag="sleeper")
    seed = int(rng.integers(9999))
    for b in part.blocks:
        p = b["p"]
        # Rust washed out of the plates, oil between the rails, pale dust in the middle of the wood.
        near = np.minimum(np.abs(p[:, 0] - CENTRE), np.abs(p[:, 0] + CENTRE))
        f = noise(p, (6, 6, 14), seed, 3)
        washed = np.exp(-((near / (0.16 + 0.05 * f)) ** 2))
        c = mix(np.ones(3), np.array([0.62, 0.44, 0.33]), 0.75 * washed)
        oil = np.exp(-(p[:, 0] / 0.35) ** 2) * smooth(-0.3, 0.6, f)
        c = c * (1 - 0.35 * oil)[:, None]
        b["c"][:, :3] *= c
    m.merge(part)
    return width


def plates(m, rng, z, top, yaw=0.0):
    """Tie plates and spikes under both rails."""
    for side in (-1, 1):
        x = side * CENTRE + rng.normal(0, 0.003)
        r = rotation((0, 1, 0), -yaw + rng.normal(0, 1.2))
        tone = np.array([0.33, 0.29, 0.27]) * rng.uniform(0.85, 1.25)
        box(m, "W_Rural_Rust", (0.255, 0.012, 0.165), (x + side * 0.008, top + 0.0045, z), 0.002, tone, matrix=r, cells=0.04, u0=rng.random(), v0=rng.random(), tag="plate")
        for s, dz in ((-1, -0.045), (1, 0.045), (-1, 0.048), (1, -0.048)):
            if rng.random() < 0.30 and dz > 0.0:
                continue
            up = 0.004 + (rng.uniform(0.01, 0.028) if rng.random() < 0.22 else 0)      # some have worked loose
            at = np.array([x + s * 0.066, top + 0.026 + up, z + dz + rng.normal(0, 0.006)])
            tilt = rotation((0, 0, 1), -s * rng.uniform(2, 9))
            box(m, "W_Rural_Rust", (0.016, 0.05, 0.016), at - (0, 0.026, 0), 0.002, tone * 1.1, matrix=tilt, tag="spike")
            box(m, "W_Rural_Rust", (0.036, 0.014, 0.028), at + tilt @ np.array([-s * 0.007, 0.0, 0]), 0.0045, tone * 1.35, matrix=tilt, tag="spike")
    for side in (-1, 1):
        # A rail anchor hooked under the foot, against the sleeper.
        if rng.random() < 0.6:
            q = z + 0.135
            tube(m, "W_Rural_Rust", curve([(side * CENTRE - 0.062, top + 0.022, q), (side * CENTRE - 0.060, top + 0.003, q), (side * CENTRE, top - 0.002, q), (side * CENTRE + 0.060, top + 0.004, q), (side * CENTRE + 0.060, top + 0.026, q)], count=14), 0.009, 7, (0.35, 0.31, 0.29), tag="anchor")


def bed_height(x):
    """The fines under the stones: just over the ground, falling into it at the bed's edge."""
    a = np.abs(x)
    return 0.012 - 0.045 * smooth(1.40, 1.72, a) - 0.40 * smooth(1.70, 2.45, a)


def ballast(m, rng, taken, seed, rail_top, weeds=0.0, count=(0.034, 0.047)):
    """The broken stone: a sheet of fines and two loose layers of stones; taken: rectangles (x0, x1, z0, z1, share kept, on top)."""
    xs = np.concatenate([np.linspace(-2.45, -1.75, 6)[:-1], np.linspace(-1.75, 1.75, 71), np.linspace(1.75, 2.45, 6)[1:]])
    zs = np.linspace(-LENGTH / 2, LENGTH / 2, 49)
    X, Z = np.meshgrid(xs, zs, indexing="ij")
    wrap = np.stack([X.ravel(), 0 * X.ravel(), Z.ravel()], 1)
    bump = noise(wrap, (6, 1, 5), 11, 3, period=(0, 0, LENGTH)).reshape(X.shape)
    Y = bed_height(X) + 0.006 * bump * (np.abs(X) < 1.6)
    p = np.stack([X, Y, Z], -1).reshape(-1, 3)
    c = np.array([0.40, 0.335, 0.265]) * (1 + 0.35 * noise(wrap, (9, 1, 10), 12, 3, period=(0, 0, LENGTH)))[:, None]
    m.add("W_Rural_Stone", p, grid_faces(len(xs), len(zs)), None, p[:, [0, 2]] / 0.35, c, tag="fines")
    at, size = [], []
    for layer, (step, y) in enumerate(((count[0], 0.004), (count[1], 0.020))):
        gx, gz = np.arange(-1.95, 1.95, step), np.arange(-LENGTH / 2, LENGTH / 2 - step * 0.2, LENGTH / round(LENGTH / step))
        A, B = np.meshgrid(gx, gz, indexing="ij")
        # The stones of a border strip are the same in every variant: they stick out into the next module, whichever it is.
        q = np.stack([A.ravel(), B.ravel()], 1)
        edge = np.minimum(q[:, 1] + LENGTH / 2, LENGTH / 2 - q[:, 1]) < 0.05
        same, own = np.random.default_rng(77 + layer), np.random.default_rng(seed + layer)
        jit, jit2 = same.normal(0, 0.30, q.shape) * step, own.normal(0, 0.30, q.shape) * step
        q = q + np.where(edge[:, None], jit * (1, 0.3), jit2)
        r, r2 = same.random((len(q), 3)), own.random((len(q), 3))
        r = np.where(edge[:, None], r, r2)
        d = step * (0.95 + 0.75 * r[:, 0] ** 2)
        keep = r[:, 1] < (1.0 if layer == 0 else 0.62) * (1 - smooth(1.42, 1.98, np.abs(q[:, 0]) + 0.12 * noise(np.stack([q[:, 0], 0 * q[:, 0], q[:, 1]], 1), (1, 1, 5 / LENGTH * 2), 15, 2, period=(0, 0, LENGTH))))
        h = bed_height(q[:, 0]) + y + 0.30 * d + 0.010 * (r[:, 2] - 0.5) + (0.012 if layer else 0) * np.exp(-((np.abs(q[:, 0]) - 1.30) / 0.14) ** 2)
        for x0, x1, z0, z1, share, on in taken:
            inside = (q[:, 0] > x0) & (q[:, 0] < x1) & (q[:, 1] > z0) & (q[:, 1] < z1)
            keep &= ~inside | ((r[:, 2] < share) & (d < 0.046))
            h = np.where(inside, on + 0.33 * d, h)
        for side in (-1, 1):
            close = np.abs(q[:, 0] - side * CENTRE) < 0.045 + 0.3 * d
            keep &= ~close
        at.append(np.stack([q[:, 0], h, q[:, 1]], 1)[keep]); size.append(d[keep])
    at, size = np.concatenate(at), np.concatenate(size)
    n = len(at)
    tone = np.array([0.60, 0.555, 0.50]) * np.clip(rng.lognormal(0, 0.26, n), 0.5, 1.6)[:, None]
    kind = rng.random(n)
    tone = np.where((kind < 0.20)[:, None], tone * (1.18, 0.98, 0.82), tone)
    tone = np.where(((kind > 0.20) & (kind < 0.34))[:, None], tone * (0.62, 0.63, 0.66), tone)
    tone = np.where((kind > 0.94)[:, None], np.array([0.86, 0.83, 0.78]) * rng.uniform(0.7, 1.05, (n, 1)), tone)
    # Rust and brake dust colour the stone beside the rails; the shoulders are greyer, dustier.
    near = np.minimum(np.abs(at[:, 0] - CENTRE), np.abs(at[:, 0] + CENTRE))
    f = noise(at, (3, 1, 5 / LENGTH * 2), 21, 2, period=(0, 0, LENGTH))
    k = np.clip(np.exp(-(near / 0.24) ** 2) * (0.75 + 0.4 * f), 0, 0.85)
    tone = mix(tone, tone * (0.78, 0.52, 0.38) + (0.03, 0.012, 0.004), k)
    # Oil and brake dust between the rails.
    tone = tone * (1 - 0.30 * np.exp(-(at[:, 0] / 0.40) ** 2) * np.clip(0.7 + 0.6 * f, 0, 1))[:, None]
    far = smooth(1.3, 1.8, np.abs(at[:, 0]))
    tone = mix(tone, tone * 0.72 + np.array([0.15, 0.115, 0.075]), 0.7 * far)
    stones(m, at, size, rng, np.clip(tone, 0.04, 1), points=13, squash=(1.0, 0.72, 0.84), soften=0.28, shapes=40)
    if weeds:
        spots = [(rng.uniform(-1.6, 1.6), rng.uniform(-1.05, 1.05), rng.uniform(0.4, 1)) for _ in range(int(12 * weeds))]
        for x, z, s in spots:
            if min(abs(x - CENTRE), abs(x + CENTRE)) > 0.13:
                tuft(m, rng, x, z, int(26 * s) + 8, 0.05 + 0.03 * s, 0.08 + 0.13 * s)
    return n


def tuft(m, rng, x, z, count, spread, tall, dry=0.45):
    a, d = rng.uniform(0, TAU, count), spread * np.sqrt(rng.random(count))
    h = tall * rng.uniform(0.35, 1.1, count)
    f = np.linspace(0, 1, 6)
    lean, bend = rng.uniform(0, TAU, count), rng.uniform(0.2, 0.95, count)
    q = np.empty((count, 6, 3))
    q[..., 0] = x + (d * np.cos(a))[:, None] + (np.cos(lean) * bend * h)[:, None] * f ** 1.8
    q[..., 2] = z + (d * np.sin(a))[:, None] + (np.sin(lean) * bend * h)[:, None] * f ** 1.8
    q[..., 1] = 0.0 + h[:, None] * (f - 0.25 * bend[:, None] * f ** 3)
    row = np.where(rng.random(count) < dry, PALETTE["grass_dry"], PALETTE["weed"] if rng.random() < 0.4 else PALETTE["grass_green"])
    blades(m, q, rng.uniform(0.002, 0.0042, count), row, rng, 0.25, thin=0.85, ao=0.45 + 0.55 * f[None] * np.ones((count, 1)), tag="tuft")


OLD, GREY, TARRY, NEWER = (0.40, 0.345, 0.29), (0.54, 0.50, 0.45), (0.25, 0.205, 0.165), (0.34, 0.26, 0.19)


def track(name, seed, tones, gap=(None, None), weeds=0.0):
    rng = np.random.default_rng(seed)
    m = Mesh(name)
    taken = []
    for z, tone in zip((-0.9, -0.3, 0.3, 0.9), tones):
        z += rng.normal(0, 0.012)
        yaw = rng.normal(0, 0.9)
        top = SLEEPER_TOP + rng.normal(0, 0.003)
        w = sleeper(m, rng, z, top, np.array(tone) * rng.uniform(0.9, 1.12), yaw)
        plates(m, rng, z, top, yaw)
        taken.append((-1.29, 1.29, z - w / 2 - 0.008, z + w / 2 + 0.008, 0.035, top))
    rails(m, rng, TOP, gap, seed)
    for i, g in enumerate(gap):
        if g is not None:
            joint(m, rng, (-1, 1)[i], g, TOP)
    n = ballast(m, rng, taken, seed, TOP, weeds)
    m.bake_ao(cell=0.010, reach=0.16, strength=0.85, floor=0.22, ground=False, limit=50_000_000)
    write_glb(os.path.join(OUT, name + ".glb"), m)
    print(f"    {n} stones")


def crossing(name, seed, worn):
    """Planks laid along the rails, bolted down, their edges chewed by ploughs; tar and stone filled in towards the asphalt."""
    rng = np.random.default_rng(seed)
    m = Mesh(name)
    top = 0.018
    rails(m, rng, top, (None, None), seed)
    x = -CENTRE + HEAD + 0.068
    inner = np.linspace(x, -x, 6)
    lanes = [(a + 0.004, b - 0.004) for a, b in zip(inner[:-1], inner[1:])]
    for s in (-1, 1):
        a = CENTRE + HEAD + 0.012
        for k in range(2):
            lo, hi = a + 0.225 * k + 0.004, a + 0.225 * (k + 1) - 0.004
            lanes.append((lo, hi) if s > 0 else (-hi, -lo))
    for a, b in lanes:
        # Board ends fall where they fall: a joint in some of the lanes.
        cuts = [-LENGTH / 2, LENGTH / 2] if rng.random() < 0.55 else [-LENGTH / 2, rng.uniform(-0.6, 0.6), LENGTH / 2]
        for z0, z1 in zip(cuts[:-1], cuts[1:]):
            tone = np.array([(0.30, 0.265, 0.225), (0.38, 0.34, 0.29), (0.24, 0.21, 0.18)][rng.integers(3)]) * rng.uniform(0.9, 1.15)
            y = top - 0.002 - rng.uniform(0, 0.006) * worn
            part = Mesh()
            plank(part, ((a + b) / 2, y - 0.045, z0 + (0.003 if z0 > -1.19 else 0)), ((a + b) / 2, y - 0.045, z1 - (0.003 if z1 < 1.19 else 0)), b - a, 0.09, rng, tone=tone, step=0.04, warp=0.002, worn=0.012, ragged=0.010 * worn,
                  splits=int(1 + 3 * worn), split=(0.006, 0.022), checks=2, rough=0.003, streak=0.28, ends_dark=0.05, tag="plank")
            seed2 = int(rng.integers(9999))
            for blk in part.blocks:
                p = blk["p"]
                f = noise(p, (5, 5, 1.6), seed2, 3)
                # Rubber and dust ground in; the crowns of the boards bare and pale.
                c = mix(np.ones(3), np.array([0.62, 0.58, 0.54]), smooth(-0.2, 0.8, f))
                c = mix(c, c * 0.6 + np.array([0.24, 0.19, 0.14]), 0.35 * smooth(0.1, 0.7, noise(p, (9, 9, 5), seed2 + 1, 3)))
                blk["c"][:, :3] *= c
            m.merge(part)
            for q in np.arange(z0 + 0.12, z1 - 0.05, 0.62):
                for dx in (-0.055, 0.055):
                    lathe(m, "W_Rural_Rust", [(0.021, -0.012), (0.021, -0.001), (0.017, 0.0015), (0.0005, 0.002)], 10, ((a + b) / 2 + dx + rng.normal(0, 0.006), y - 0.002, q + rng.normal(0, 0.01)), c=(0.40, 0.36, 0.33), tag="lag")
    # Dirt and small stones in the flangeways and between the boards.
    zs = np.linspace(-LENGTH / 2, LENGTH / 2, 41)
    xs = np.linspace(-1.36, 1.36, 90)
    X, Z = np.meshgrid(xs, zs, indexing="ij")
    w = np.stack([X.ravel(), 0 * X.ravel(), Z.ravel()], 1)
    p = np.stack([X.ravel(), top - 0.047 + 0.009 * noise(w, (12, 1, 10), 31, 3, period=(0, 0, LENGTH)), Z.ravel()], 1)
    m.add("W_Rural_Soil", p, grid_faces(len(xs), len(zs)), None, p[:, [0, 2]] / 0.8, np.array([0.27, 0.235, 0.20]), tag="dirt")
    n = 420
    q = np.stack([rng.choice([-1, 1], n) * (CENTRE - HEAD - rng.uniform(0.012, 0.055, n)), np.full(n, top - 0.030), rng.uniform(-1.19, 1.19, n)], 1)
    stones(m, q, rng.uniform(0.008, 0.026, n), rng, np.array([0.40, 0.37, 0.33]) * rng.uniform(0.6, 1.5, (n, 1)), tag="grit", points=8, shapes=8)
    # The strip of asphalt laid against the planks, older and paler than fresh tar, crumbling where it meets the road.
    for s in (-1, 1):
        xs = np.concatenate([np.linspace(0, 0.34, 9), np.linspace(0.355, 0.50, 12)]) + CENTRE + HEAD + 0.462
        X, Z = np.meshgrid(xs * s, np.linspace(-LENGTH / 2, LENGTH / 2, 121), indexing="ij")
        w = np.stack([X.ravel(), 0 * X.ravel(), Z.ravel()], 1)
        d = np.abs(X.ravel()) - xs[0]
        f = noise(w, (7, 1, 5), 41, 3, period=(0, 0, LENGTH))
        line = noise(w * (0, 0, 1), (1, 1, 5 / LENGTH * 4), 43, 4, 0.65, period=(0, 0, LENGTH))
        y = (top - 0.005) - 0.008 * d / 0.4 - 0.030 * smooth(0.395, 0.425, d + 0.030 * line) + 0.002 * noise(w, (24, 1, 25), 42, 3, period=(0, 0, LENGTH))
        # Sealed cracks along the boards, tyre polish and dust in the middle.
        c = np.array([0.31, 0.30, 0.285]) * (1 + 0.25 * f)[:, None]
        c = c * (1 - 0.55 * np.exp(-((d - 0.012) / 0.014) ** 2) - 0.45 * np.exp(-((d + 0.030 * line - 0.375) / 0.018) ** 2))[:, None]
        p = np.stack([X.ravel(), y, Z.ravel()], 1)
        m.add("W_Rural_Stone", p, grid_faces(len(xs), 121, flip=s < 0), None, p[:, [0, 2]] / 0.45, np.clip(c, 0.05, 1), tag="fillet")
    m.bake_ao(cell=0.010, reach=0.10, strength=0.8, floor=0.25, ground=False)
    write_glb(os.path.join(OUT, name + ".glb"), m)


def crossbuck(name="crossbuck", seed=531):
    """Two boards of enamelled aluminium on a white post whose paint has peeled; bolts bleed rust, something has bent a corner."""
    rng = np.random.default_rng(seed)
    m = Mesh(name)
    post = Mesh()
    plank(post, (0, -0.5, 0), (0.012, 3.42, -0.008), 0.138, 0.138, rng, up=(0, 0, 1), tone=(0.55, 0.52, 0.48), step=0.020, warp=0.012, worn=0.010, splits=2, split=(0.007, 0.03), checks=2, streak=0.25, column=0.009, tag="post")
    post.each(lambda b: b.update(uv=b["uv"]))
    f1 = lambda p: 0.42 + noise(p, (30, 2.6, 30), 61, 3, 0.55) + 0.55 * noise(p, (3, 1.1, 3), 62, 2) - 0.9 * (1 - smooth(0.05, 0.6, p[:, 1])) - 0.5 * smooth(3.2, 3.45, p[:, 1])
    white = lambda p: dirt(np.array([0.74, 0.73, 0.70]) * (1 + 0.06 * noise(p, (20, 2, 20), 63, 3))[:, None], p)

    def dirt(c, p):
        k = 0.65 * (1 - smooth(0.1, 0.9, p[:, 1] + 0.25 * noise(p, (12, 2, 12), 64, 3)))
        k = np.clip(k + 0.25 * smooth(0.2, 0.9, noise(p, (16, 1.2, 16), 65, 3)), 0, 0.85)
        return mix(c, np.array([0.36, 0.28, 0.20]), k)
    peel(post, "post", "W_Rural_Paint", f1, white)
    m.merge(post)
    # The boards: CROSSING rising to the right in front, RAIL ROAD falling behind it.
    for text, turn, z, bent in (("railroad", -45, 0.074, 0.0), ("crossing", 45, 0.0785, 0.03)):
        board(m, rng, text, turn, (0.004, 2.92, z), bent)
    # Strip of white sheeting up the front of the post.
    a, b = np.meshgrid(np.linspace(-0.025, 0.025, 3), np.linspace(0.65, 2.05, 24), indexing="ij")
    p = np.stack([a + 0.005, b, np.full(a.shape, 0.0706)], -1).reshape(-1, 3)
    c = mix(np.array([0.8, 0.8, 0.78]), np.array([0.40, 0.32, 0.23]), np.clip(0.45 * smooth(0.0, 0.8, noise(p, (30, 4, 1), 71, 3)) + 0.5 * (1 - smooth(0.6, 1.1, p[:, 1])), 0, 1))
    m.add("W_Rural_Reflector", p, grid_faces(3, 24, flip=True), None, p[:, :2] / 0.05, c, tag="strip")
    m.bake_ao(cell=0.014, reach=0.25, strength=0.6, floor=0.4)
    write_glb(os.path.join(OUT, name + ".glb"), m)


def board(m, rng, text, turn, at, bent):
    from rural_poles import atlas
    r = atlas()[text]
    (u0, v0, u1, v1), (w, h) = r["uv"], r["size"]
    na, nb = 62, 13
    a, b = np.meshgrid(np.linspace(-0.5, 0.5, na), np.linspace(-0.5, 0.5, nb), indexing="ij")
    x, y = a * w, b * h
    # Rounded corners, a dished centre, one end folded back a little.
    cr = 0.025
    dx, dy = np.abs(x) - (w / 2 - cr), np.abs(y) - (h / 2 - cr)
    out = (dx > 0) & (dy > 0)
    k = np.where(out, cr / np.maximum(np.hypot(np.maximum(dx, 0), np.maximum(dy, 0)), cr), 1)
    x = np.where(out, np.sign(x) * (w / 2 - cr + dx * k), x)
    y = np.where(out, np.sign(y) * (h / 2 - cr + dy * k), y)
    p0 = np.stack([x, y, 0 * x], -1).reshape(-1, 3)
    z = 0.004 * noise(p0, 3.5, int(rng.integers(999)), 2) - bent * np.clip(p0[:, 0] - 0.42 + 0.3 * p0[:, 1], 0, 1) ** 1.3 * 6
    q = p0 + np.stack([0 * z, 0 * z, z], 1)
    rot = rotation((0, 0, 1), turn)
    uv = np.stack([u0 + (a + 0.5) * (u1 - u0), v1 + (b + 0.5) * (v0 - v1)], -1).reshape(-1, 2)
    p = q @ rot.T + at
    grime = np.clip(0.30 * smooth(-0.1, 0.8, noise(p, (9, 1.1, 9), 81, 3)) + 0.25 * smooth(0.3, 0.9, noise(p, (22, 14, 22), 82, 2)), 0, 0.8)
    c = mix(np.ones(3), np.array([0.62, 0.54, 0.44]), grime)
    holes = [(-0.055, 0.0), (0.055, 0.0)] if text == "crossing" else [(-0.10, 0.0), (0.10, 0.0)]
    for hx, hy in holes:
        o = np.array([hx, hy, 0]) @ rot.T + at
        d = p - o
        run = np.exp(-(d[:, 0] / 0.012) ** 2) * np.where(d[:, 1] < 0, np.clip(1 + d[:, 1] / 0.16, 0, 1), np.exp(-(d[:, 1] / 0.012) ** 2))
        c = mix(c, np.array([0.42, 0.22, 0.12]), 0.75 * run)
        bolt(m, o + (0, 0, 0.002), (0, 0, 1), 0.016, "hex", c=(0.75, 0.62, 0.55))
    # Somebody's target practice: two dents with rust in them.
    if text == "crossing":
        for hx, hy in ((0.36, 0.03), (-0.31, -0.055)):
            o = np.array([hx, hy, 0]) @ rot.T + at
            d2 = ((p - o)[:, :2] ** 2).sum(1)
            p[:, 2] -= 0.012 * np.exp(-d2 / 0.010 ** 2)
            c = mix(c, np.array([0.25, 0.13, 0.08]), 0.9 * np.exp(-d2 / 0.007 ** 2))
    f = grid_faces(na, nb, flip=True)
    m.add("W_Rural_Sign", p, f, None, uv, c, tag="board")
    m.add("W_Rural_Paint", p - (0, 0, 0.0022), f[:, ::-1], None, p[:, :2] / 1.6, np.array([0.50, 0.50, 0.49]) * mix(1.0, 0.75, grime)[:, None], tag="board")


def palette():
    with open(os.path.join(ROOT, "textures", "plants_palette.json"), encoding="utf-8") as f:
        return {k: v["v"] for k, v in json.load(f)["rows"].items()}


PALETTE = palette()

THINGS = {
    "track_1": lambda n: track(n, 501, (OLD, GREY, OLD, TARRY)),
    "track_2": lambda n: track(n, 502, (GREY, NEWER, OLD, GREY), weeds=0.9),
    "track_3": lambda n: track(n, 503, (TARRY, OLD, OLD, GREY), gap=(0.0, None), weeds=0.3),
    "track_4": lambda n: track(n, 504, (OLD, OLD, GREY, NEWER), gap=(None, 0.0), weeds=0.6),
    "crossing_1": lambda n: crossing(n, 511, 0.6),
    "crossing_2": lambda n: crossing(n, 512, 1.0),
    "crossbuck": crossbuck,
}

if __name__ == "__main__":
    print("railway")
    for name, make in THINGS.items():
        if len(sys.argv) < 2 or name in sys.argv[1:]:
            make(name)
