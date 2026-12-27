"""The power line's poles and the roadside delineators: Import/World/Rural/poles/*.glb and delineators/*.glb. Usage: python rural_poles.py [name ...]

pole_1..4 stand in the frame of the game's own pole (game/src/PowerLineBuilder.cs, Instanced-9): x along the line, y up, z across. The
three conductors lie on the insulators at y = 9.72, z = -1.05, 0 and 1.05, x = 0 whatever the pole's lean: it is the foot that moves.
pole_5 has a second arm for a line that leaves at an angle, pole_6 is where the line ends; yard_pole_1..2, guy_anchor, service_mast_1..2 and yard_lamp are what a farm hangs on it (rural_lines.py sets them all).
wire_1m is a metre of conductor along y, centred, as Instanced-Wire is.
delineator_1..6 replace the marker posts (WorldBuilder.MarkerPostMesh, Instanced-0..7): 1.05 m high, the reflector's face towards -z,
centred 0.91 m up; the reflector is a material slot of its own (W_Rural_Reflector), white, for the engine to tint amber or leave."""
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rural_lib import ROOT, TAU, TEX, Mesh, bolt, box, curve, grid_faces, lathe, lin, log, loft, matrix, mix, noise, plank, rotation, smooth, tube, unit, write_glb

WIRE_Y, ARM_Y, ACROSS = 9.72, 9.40, 1.05
ARM = (0.095, 0.118, 2.44)            # the crossarm: along the line, up, across it
GREY_STEEL = np.array([0.40, 0.40, 0.39])


def atlas():
    with open(os.path.join(TEX, "sign_atlas.json"), encoding="utf-8") as f:
        return json.load(f)


def plate(m, name, centre, right, up, scale=1.0, bend=0.0, c=1.0, back=True, thick=0.0012):
    """A small sign out of the atlas on a sheet of metal; bend: radius of the surface it is nailed round (0: flat)."""
    r = atlas()[name]
    (u0, v0, u1, v1), (w, h) = r["uv"], np.array(r["size"]) * scale
    right, up = unit(right), unit(up)
    n = np.cross(right, up)
    a, b = np.meshgrid(np.linspace(-0.5, 0.5, 7), np.linspace(-0.5, 0.5, 4), indexing="ij")
    off = bend - np.sqrt(np.maximum(bend ** 2 - (a * w) ** 2, 0)) if bend else 0 * a
    p = np.asarray(centre) + right * (a * w)[..., None] + up * (b * h)[..., None] - n * off[..., None]
    uv = np.stack([u0 + (a + 0.5) * (u1 - u0), v1 + (b + 0.5) * (v0 - v1)], -1)
    m.add("W_Rural_Sign", p.reshape(-1, 3), grid_faces(7, 4, flip=True), None, uv.reshape(-1, 2), c, tag="plate")
    if back:
        m.add("W_Rural_Paint", (p - n * thick).reshape(-1, 3), grid_faces(7, 4), None, np.stack([a * w, b * h], -1).reshape(-1, 2), 0.45, tag="plate")


# ---- insulators and hardware -----------------------------------------------------------------------------------------------------

BROWN_GLAZE, GREY_GLAZE, AQUA = np.array([0.085, 0.030, 0.016]), np.array([0.33, 0.36, 0.37]), np.array([0.10, 0.26, 0.24])


def insulator(m, at, kind, rng):
    """A pin insulator whose top groove carries the wire at `at`; its steel pin stands on the arm."""
    x, y, z = at
    top = y - 0.006
    if kind == "glass":
        prof = [(0.018, -0.115), (0.045, -0.118), (0.047, -0.112), (0.043, -0.080), (0.040, -0.060), (0.034, -0.052), (0.031, -0.043), (0.034, -0.034), (0.036, -0.020), (0.033, -0.006), (0.022, 0.004), (0.0005, 0.006)]
        colour, sides = AQUA, 20
    else:
        prof = [(0.022, -0.105), (0.058, -0.112), (0.070, -0.108), (0.071, -0.100), (0.060, -0.082), (0.047, -0.070), (0.043, -0.058), (0.040, -0.046), (0.044, -0.038), (0.047, -0.026), (0.044, -0.014), (0.036, -0.004), (0.030, 0.000), (0.026, 0.004), (0.0005, 0.005)]
        colour, sides = (BROWN_GLAZE if kind == "brown" else GREY_GLAZE), 24
    lathe(m, "W_Rural_Glaze", prof, sides, (x, top, z), c=colour * rng.uniform(0.85, 1.15), tag="insulator")
    foot = ARM_Y + ARM[1] / 2
    tube(m, "W_Rural_Rust", [(x, foot - 0.02, z), (x, top - 0.06, z)], 0.0095, 8, (0.75, 0.72, 0.70), tag="pin")
    lathe(m, "W_Rural_Rust", [(0.027, 0), (0.027, 0.006), (0.016, 0.011), (0.0005, 0.012)], 12, (x, foot, z), c=(0.75, 0.72, 0.70), hard=(1,), tag="pin")
    bolt(m, (x, ARM_Y - ARM[1] / 2, z), (0, -1, 0), 0.022, "square", c=(0.7, 0.66, 0.64))
    # The tie wire: a turn round the neck and a few laps on the conductor either side.
    a = np.linspace(0, TAU, 25)
    tube(m, "W_Rural_Paint", np.stack([x + 0.043 * np.cos(a), top - 0.043 + 0 * a, z + 0.043 * np.sin(a)], 1), 0.0026, 5, 0.36, caps=False, tag="tie")
    for s in (-1, 1):
        a = np.linspace(0, TAU * 7, 70)
        d = 0.03 + 0.012 * a / TAU * 1.6
        tube(m, "W_Rural_Paint", np.stack([x + s * d, WIRE_Y - 0.065 * d - 0.001 + 0.0075 * np.cos(a), z + 0.0075 * np.sin(a)], 1), 0.0026, 5, 0.36, caps=False, tag="tie")


def crossarm(m, rng, tone, wooden_braces=False, checks=2):
    a, b = (0, ARM_Y, -ARM[2] / 2), (0, ARM_Y, ARM[2] / 2)
    plank(m, a, b, ARM[0], ARM[1], rng, tone=tone, step=0.05, warp=0.008, worn=0.010, checks=checks, ragged=0.006, streak=0.24, tag="arm")
    # Rain and sun have opened its top.
    for z in (-0.72, 0.31, 0.78):
        if rng.random() < 0.8:
            box(m, "W_Rural_Wood", (0.0025, 0.002, rng.uniform(0.2, 0.6)), (rng.uniform(-0.02, 0.02), ARM_Y + ARM[1] / 2 - 0.0002, z), 0.0005, 0.12, tag="check")
    drop = 0.46
    for s in (-1, 1):
        p, q = np.array([-0.050, ARM_Y - 0.02, s * 0.60]), np.array([-0.050, ARM_Y - drop, s * 0.02])
        if wooden_braces:
            plank(m, p + (p - q) * 0.06, q - (p - q) * 0.02, 0.030, 0.052, rng, up=np.cross(unit(q - p), (1, 0, 0)), tone=np.array(tone) * 0.85, step=0.08, tag="brace")
        else:
            d = unit(q - p)
            r = np.stack([(1, 0, 0), d, np.cross((1, 0, 0), d)], 1)
            box(m, "W_Rural_Rust", (0.006, np.linalg.norm(q - p) + 0.06, 0.032), (p + q) / 2, 0.0015, (0.85, 0.82, 0.80), matrix=r, cells=0.05, tag="brace")
        bolt(m, p + (0.098, 0.0, 0), (1, 0, 0), 0.020, "square", c=(0.75, 0.7, 0.68))
    bolt(m, (-0.045, ARM_Y - drop, 0), (1, 0, 0), 0.024, "square", c=(0.75, 0.7, 0.68))
    bolt(m, (ARM[0] / 2, ARM_Y, 0), (1, 0, 0), 0.030, "square", c=(0.8, 0.75, 0.72))


def pole_shaft(m, rng, tone, low, lean, tarred=1.0, checks=6, r=(0.158, 0.112), crook=0.03, top=9.53):
    """The shaft: its head behind the arm's middle, its foot where the lean has left it. low: the tone of the treated butt."""
    head = np.array([-(ARM[0] / 2 + r[1] - 0.006), 0.0])
    ys = np.array([y for y in (-1.0, 0.0, 1.5, 3.2, 5.0, 6.8, 8.4, 9.0) if y < top - 0.3] + [top])
    down = (9.0 - ys) / 9.0
    foot = np.array(lean) * 9.0
    xz = head[None] + np.clip(down, 0, None)[:, None] * foot[None]
    xz[:, 0] += crook * np.sin(np.clip(down, 0, 1) * np.pi) * rng.choice([-1, 1])
    xz[:, 1] += crook * 0.7 * np.sin(np.clip(down, 0, 1) * np.pi * 1.7) * rng.choice([-1, 1])
    part = Mesh()
    log(part, np.stack([xz[:, 0], ys, xz[:, 1]], 1), r[0], r[1], rng, sides=26, step=0.055, checks=checks, knots=0.55, tone=(1, 1, 1), ends=("none", "saw"), lumps=0.022,
        streak=0.20, check_depth=0.42, check_width=0.013, spiral=rng.normal(0, 0.05), end_tone=np.array(tone) * 0.8)
    seed = int(rng.integers(9999))
    axis = lambda y: np.stack([np.interp(y, ys, xz[:, 0]), np.interp(y, ys, xz[:, 1])], 1)
    for b in part.blocks:
        p = b["p"]
        a = axis(p[:, 1])
        ang = np.arctan2(p[:, 2] - a[:, 1], p[:, 0] - a[:, 0])
        y = p[:, 1]
        ring = np.stack([np.cos(ang) * 1.0, y, np.sin(ang) * 1.0], 1)
        # The preservative: black at the ground, running down in tongues from the checks, bleached out towards the top.
        tongues = noise(ring, (5.0, 0.28, 5.0), seed, 3)
        tar = np.clip(1.15 - smooth(0.2, 3.4, y + 1.5 * tongues), 0, 1) * tarred
        bleed = smooth(0.25, 0.75, noise(ring, (8.0, 0.35, 8.0), seed + 1, 2)) * 0.55 * tarred
        c = mix(np.array(tone), np.array(low), np.clip(tar + bleed * (1 - tar), 0, 1))
        weather = smooth(6.5, 9.5, y + 0.8 * noise(ring, (2, 0.5, 2), seed + 2, 2))
        c = mix(c, np.array([0.56, 0.55, 0.53]), 0.45 * weather)
        # Climbers' gaffs: small torn dents up two sides.
        gaff = smooth(0.62, 0.8, noise(ring, (13, 9, 13), seed + 3)) * smooth(0.5, 1.5, y) * (1 - smooth(7.8, 8.8, y))
        c = c * (1 - 0.45 * gaff)[:, None]
        mud = 1 - smooth(0.05, 0.45, y + 0.12 * tongues)
        c = mix(c, np.array([0.42, 0.34, 0.25]), 0.55 * mud)
        b["c"][:, :3] *= c
    m.merge(part)
    return lambda y: np.array([np.interp(y, ys, xz[:, 0]), y, np.interp(y, ys, xz[:, 1])]), lambda y: r[0] + (r[1] - r[0]) * (np.asarray(y) + 1.0) / (top + 1.0)


def on_pole(axis, radius, y, angle, off=0.0):
    a = axis(y)
    n = np.array([np.cos(angle), 0, np.sin(angle)])
    return a + n * (radius(y) + off), n


def ground_wire(m, rng, axis, radius, angle, top=9.1, guard=2.4):
    ys = np.linspace(-0.05, top, 90)
    p = np.array([on_pole(axis, radius, y, angle + 0.05 * np.sin(y * 1.7), 0.003)[0] for y in ys])
    tube(m, "W_Rural_Rust", p, 0.0032, 5, (0.62, 0.66, 0.60), caps=False, tag="earth")
    for y in np.arange(guard + 0.4, top, 0.62):
        q, n = on_pole(axis, radius, y, angle + 0.05 * np.sin(y * 1.7), 0.001)
        t = np.cross(n, (0, 1, 0))
        tube(m, "W_Rural_Rust", curve([q - t * 0.010 - n * 0.004, q - t * 0.009 + n * 0.006, q + n * 0.0085, q + t * 0.009 + n * 0.006, q + t * 0.010 - n * 0.004], count=7), 0.0018, 4, (0.7, 0.66, 0.62), caps=False, tag="staple")
    # The half-round moulding that covers it at the bottom.
    ys = np.linspace(-0.1, guard, 26)
    a = np.linspace(-np.pi / 2, np.pi / 2, 9)
    sec = []
    for y in ys:
        q, n = on_pole(axis, radius, y, angle, -0.004)
        t = np.cross(n, (0, 1, 0))
        sec.append(q + t * 0.021 * np.sin(a)[:, None] + n * 0.024 * np.cos(a)[:, None])
    c = np.array([0.42, 0.40, 0.37]) * (1 + 0.15 * noise(np.stack([np.repeat(ys, 9), np.tile(a, 26)], 1), (1.2, 1.0), 4, 3))[:, None]
    dirt = (1 - smooth(0.0, 0.5, np.repeat(ys, 9)))[:, None]
    loft(m, "W_Rural_Paint", np.array(sec)[:, ::-1], (c * (1 - 0.55 * dirt)).reshape(26, 9, 3), close=False, caps=False, tag="guard")


def transformer(m, rng, axis, radius):
    """A 15 kVA can under the arm with its cut-out, arrester, leads, and the service down to a meter."""
    y0, y1, r = 7.62, 8.36, 0.205
    a = axis(8.0)
    c = np.array([a[0] + radius(8.0) + 0.075 + r, 0, a[2]])
    grey = np.array([0.50, 0.52, 0.52])
    prof = [(0.0005, y0 + 0.012), (r - 0.03, y0 + 0.006), (r - 0.008, y0), (r, y0 + 0.012)] + [(r, y) for y in np.linspace(y0 + 0.05, y1 - 0.03, 14)] + [(r + 0.012, y1 - 0.025), (r + 0.013, y1 - 0.002), (r + 0.006, y1 + 0.006), (r - 0.03, y1 + 0.022), (0.06, y1 + 0.045), (0.0005, y1 + 0.046)]
    can = Mesh()
    lathe(can, "W_Rural_Paint", prof, 40, c, c=grey / 0.78, hard=(3, 18, 20), tag="can")
    seed = int(rng.integers(999))
    for b in can.blocks:
        p = b["p"]
        ang = np.arctan2(p[:, 2] - c[2], p[:, 0] - c[0])
        ring = np.stack([np.cos(ang), p[:, 1], np.sin(ang)], 1)
        run = smooth(0.25, 0.8, noise(ring, (9, 0.7, 9), seed, 3)) * smooth(y0 + 0.1, y1, p[:, 1])
        b["c"][:, :3] = mix(b["c"][:, :3], np.array([0.30, 0.17, 0.10]), 0.55 * run) * (1 + 0.10 * noise(ring, (3, 2, 3), seed + 1, 2))[:, None]
        low = 1 - smooth(y0, y0 + 0.12, p[:, 1])
        b["c"][:, :3] = mix(b["c"][:, :3], np.array([0.26, 0.15, 0.09]), 0.7 * low * smooth(-0.2, 0.5, noise(ring, (6, 5, 6), seed + 2, 2)))
    m.merge(can)
    for y in (y0 + 0.16, y1 - 0.16):
        box(m, "W_Rural_Paint", (0.10, 0.06, 0.09), (c[0] - r - 0.035, y, c[2]), 0.006, 0.42, tag="hanger")
        bolt(m, (c[0] - r - 0.02, y, c[2] + 0.046), (0, 0, 1), 0.018)
    for s in (-1, 1):
        box(m, "W_Rural_Paint", (0.012, 0.05, 0.045), (c[0] + 0.02, y1 - 0.055, c[2] + s * (r + 0.02)), 0.004, 0.45, tag="lug")
    # Its high-voltage bushing on the lid.
    hv = np.array([c[0] + 0.05, y1 + 0.04, c[2] - 0.05])
    ribs = [(0.030, 0)]
    for k in range(4):
        h = 0.02 + 0.045 * k
        ribs += [(0.027, h), (0.050 - 0.004 * k, h + 0.012), (0.046 - 0.004 * k, h + 0.018), (0.026, h + 0.024)]
    ribs += [(0.022, 0.20), (0.0005, 0.205)]
    lathe(m, "W_Rural_Glaze", ribs, 18, hv, c=BROWN_GLAZE, tag="bushing")
    tip = hv + (0, 0.215, 0)
    tube(m, "W_Rural_Steel", [hv + (0, 0.2, 0), tip], 0.008, 7, 0.8, tag="stud")
    # The fused cut-out hung from the arm.
    k = np.array([0.075, ARM_Y - 0.03, 0.46])
    box(m, "W_Rural_Paint", (0.10, 0.035, 0.006), k + (-0.02, 0.0, 0), 0.002, 0.40, tag="bracket")
    top, low = k + (0.10, 0.06, 0), k + (0.05, -0.26, 0)
    d = unit(low - top)
    body = [(0.018, 0)] + sum([[(0.024, h), (0.042, h + 0.010), (0.040, h + 0.016), (0.023, h + 0.022)] for h in np.arange(0.03, 0.27, 0.036)], []) + [(0.018, 0.31), (0.0005, 0.312)]
    lathe(m, "W_Rural_Glaze", body, 14, top - (0.02, 0, 0), d, c=GREY_GLAZE, tag="cutout")
    fuse = np.array([0.075, 0, 0])
    tube(m, "W_Rural_Paint", [top + fuse * 0.9 + (0, 0.02, 0), low + fuse * 1.25], 0.013, 10, (0.30, 0.17, 0.11), tag="fuse")
    for q in (top + fuse * 0.45, low + fuse * 0.6):
        box(m, "W_Rural_Steel", (0.09, 0.016, 0.022), q, 0.003, 0.6, tag="contact")
    # The arrester on the can's flank.
    lathe(m, "W_Rural_Glaze", [(0.012, 0)] + sum([[(0.018, h), (0.036, h + 0.009), (0.034, h + 0.014), (0.018, h + 0.02)] for h in np.arange(0.02, 0.17, 0.032)], []) + [(0.012, 0.20), (0.0005, 0.202)], 14, (c[0] + 0.12, y1 + 0.03, c[2] + 0.13), c=(0.16, 0.17, 0.18), tag="arrester")
    # Two and a half times as thick as they are: at nine millimetres a lead was thinner than a rendered pixel from ten metres on, and in motion it blinked between a whole curve and two scraps (0.98).
    lead = lambda pts, rr=0.012, col=(0.07, 0.07, 0.07): tube(m, "W_Rural_Paint", curve(pts, step=0.03), rr, 6, col, tag="lead")
    lead([(0.02, WIRE_Y - 0.004, ACROSS - 0.10), (0.10, WIRE_Y - 0.10, 0.82), (0.17, 9.52, 0.55), top + fuse * 0.6 + (0, 0.02, 0)])
    lead([low + fuse * 0.8, low + (0.10, -0.12, -0.10), tip + (0.02, 0.20, 0.10), tip])
    lead([tip, tip + (0.05, 0.05, 0.05), (c[0] + 0.12, y1 + 0.26, c[2] + 0.13)])
    # Three low-voltage bushings on the side, their leads to the weatherhead of the riser.
    riser = 2.35
    q, n = on_pole(axis, radius, 7.0, riser, 0.040)
    for i, z in enumerate((-0.10, 0.0, 0.10)):
        b0 = np.array([c[0] + np.sqrt(r * r - (0.085 + z * 0.4) ** 2) * 0.55, y1 - 0.13, c[2] + r * 0.80]) + (z * 0.9, 0, -abs(z) * 0.25)
        lathe(m, "W_Rural_Glaze", [(0.022, 0), (0.024, 0.03), (0.016, 0.045), (0.014, 0.06), (0.0005, 0.062)], 10, b0, (0, 0, 1), c=GREY_GLAZE, tag="lv")
        lead([b0 + (0, 0, 0.055), b0 + (-0.02, -0.12, 0.12), (axis(7.5)[0] + 0.10, 7.45, 0.33 - 0.03 * i), q + n * 0.04 + (0, 0.16 + 0.02 * i, 0.0), q + (0, 0.05, 0)])
    ys = np.linspace(1.75, 7.0, 40)
    pipe = np.array([on_pole(axis, radius, y, riser, 0.034)[0] for y in ys])
    dirty = 1 + 0.12 * noise(np.stack([ys, 0 * ys], 1), 0.9, 3, 3)
    tube(m, "W_Rural_Paint", pipe, 0.027, 12, np.array([0.40, 0.41, 0.42]) * dirty[:, None], tag="riser")
    lathe(m, "W_Rural_Paint", [(0.034, -0.05), (0.040, 0.0), (0.050, 0.05), (0.046, 0.10), (0.020, 0.125), (0.0005, 0.127)], 14, pipe[-1], c=(0.42, 0.43, 0.44), tag="weatherhead")
    for y in (2.4, 3.9, 5.4, 6.7):
        q, n = on_pole(axis, radius, y, riser, 0.034)
        t = np.cross(n, (0, 1, 0))
        a = np.linspace(-0.5, np.pi + 0.5, 14)
        tube(m, "W_Rural_Rust", q + t * 0.030 * np.cos(a)[:, None] + n * 0.030 * np.sin(a)[:, None], 0.0035, 5, (0.8, 0.78, 0.76), tag="strap")
    q, n = on_pole(axis, radius, 1.55, riser, 0.075)
    t = np.cross(n, (0, 1, 0))
    rot = np.stack([t, (0, 1, 0), np.cross(t, (0, 1, 0))], 1)
    rot = rot if np.linalg.det(rot) > 0 else np.stack([-t, (0, 1, 0), np.cross(-t, (0, 1, 0))], 1)
    box(m, "W_Rural_Paint", (0.27, 0.42, 0.12), q, 0.008, (0.46, 0.47, 0.47), matrix=rot, cells=0.05, tag="meterbox")
    f = q + n * 0.060
    lathe(m, "W_Rural_Paint", [(0.092, -0.01), (0.092, 0.022), (0.084, 0.028)], 24, f + (0, 0.07, 0), n, c=0.5, hard=(1,), tag="meterring")
    lathe(m, "W_Rural_Glass", [(0.084, 0.02), (0.080, 0.07), (0.064, 0.098), (0.0005, 0.108)], 24, f + (0, 0.07, 0), n, c=(0.10, 0.11, 0.11), tag="meter")
    ys = np.linspace(-0.15, 1.36, 14)
    tube(m, "W_Rural_Paint", np.array([on_pole(axis, radius, y, riser, 0.034)[0] for y in ys]), 0.027, 12, (0.36, 0.36, 0.36), tag="riser")


def tag_on(m, rng, axis, radius, y, angle, name, scale=1.0, tilt=0.0):
    q, n = on_pole(axis, radius, y, angle, 0.004)
    right = np.cross((0, 1, 0), n)
    up = unit(np.array([0, 1.0, 0]) + right * tilt)
    plate(m, name, q, np.cross(up, n), up, scale, bend=radius(y) + 0.004)
    for s in (-1, 1):
        bolt(m, q + right * s * 0.0 + np.array([0, s * 0.022 * scale, 0]) + n * 0.001, n, 0.007, "nail")


def second_arm(m, rng, tone, kind, wooden=False):
    """An arm a quarter turn round, 0.90 m below the first, for the line that leaves the pole at an angle, and the three jumpers down to it."""
    part = Mesh()
    crossarm(part, rng, tone, wooden)
    for z in (-ACROSS, 0.0, ACROSS):
        insulator(part, (0, WIRE_Y, z), kind, rng)
    at = -(ARM[0] / 2 + 0.112 - 0.006)
    m.merge(part.moved(matrix(rotation((0, 1, 0), 90), (at, -0.90, at))))
    for start, through, end in (((0.16, -ACROSS), (-0.55, 9.18, -1.02), (at - ACROSS, -0.07)), ((0.22, 0.0), (0.34, 9.16, -0.30), (at + 0.10, -0.02)), ((0.16, ACROSS), (0.78, 9.18, 0.86), (at + ACROSS, 0.07))):
        tube(m, "W_Rural_Paint", curve([(start[0], WIRE_Y - 0.004, start[1]), (start[0] * 0.8, WIRE_Y - 0.12, start[1]), through, (end[0], WIRE_Y - 0.90 - 0.10, at + end[1] * 1.4), (end[0], WIRE_Y - 0.904, at + end[1])], step=0.05), 0.0045, 6, (0.10, 0.10, 0.10), tag="lead")


def strain(m, rng, tone):
    """What a line ends on: a second arm behind the shaft, and on the first one, towards the last span, an eye bolt, two bells and a clamp for each conductor (x = 0.52, y = ARM_Y); its tail goes over the pin insulator."""
    back = -(ARM[0] + 2 * 0.112 - 0.012)
    plank(m, (back, ARM_Y, -ARM[2] / 2), (back, ARM_Y, ARM[2] / 2), ARM[0], ARM[1], rng, tone=np.array(tone) * 0.92, step=0.06, warp=0.006, worn=0.010, checks=2, ragged=0.006, streak=0.24, tag="arm")
    for z in (-0.86, 0.86):
        tube(m, "W_Rural_Rust", [(back - 0.09, ARM_Y, z), (0.09, ARM_Y, z)], 0.008, 7, (0.75, 0.72, 0.70), tag="pin")
    for z in (-ACROSS, 0.0, ACROSS):
        tube(m, "W_Rural_Rust", [(back - 0.09, ARM_Y - 0.03, z), (0.11, ARM_Y - 0.012, z)], 0.009, 7, (0.75, 0.72, 0.70), tag="pin")
        for x in (0.115, 0.255):
            lathe(m, "W_Rural_Glaze", [(0.012, 0.0), (0.030, 0.006), (0.034, 0.040), (0.052, 0.052), (0.088, 0.066), (0.090, 0.074), (0.070, 0.078), (0.040, 0.074), (0.014, 0.080)], 20, (x, ARM_Y - 0.008, z), (1, 0, 0),
                  c=GREY_GLAZE * rng.uniform(0.85, 1.1), tag="insulator")
            tube(m, "W_Rural_Rust", [(x + 0.07, ARM_Y - 0.008, z), (x + 0.142, ARM_Y - 0.006, z)], 0.010, 7, (0.7, 0.67, 0.65), tag="pin")
        box(m, "W_Rural_Steel", (0.13, 0.030, 0.034), (0.455, ARM_Y - 0.002, z), 0.006, 0.55, tag="clamp")
        for x in (0.425, 0.475):
            bolt(m, (x, ARM_Y + 0.013, z), (0, 1, 0), 0.014)
        tube(m, "W_Rural_Paint", curve([(0.49, ARM_Y - 0.004, z), (0.40, ARM_Y + 0.17, z + 0.05), (0.18, WIRE_Y - 0.03, z + 0.02), (0.02, WIRE_Y - 0.003, z), (-0.16, WIRE_Y - 0.02, z)], step=0.03), 0.0065, 6, (0.30, 0.30, 0.31), tag="lead")


def guy_band(m, axis, radius, y, angle):
    """The strap and the eye a guy wire is made fast to."""
    a = np.linspace(0, TAU, 33)
    q = axis(y)
    for dy in (-0.035, 0.035):
        tube(m, "W_Rural_Rust", np.stack([q[0] + (radius(y) + 0.003) * np.cos(a), y + dy + 0 * a, q[2] + (radius(y) + 0.003) * np.sin(a)], 1), 0.006, 5, (0.75, 0.72, 0.70), caps=False, tag="strap")
    p, n = on_pole(axis, radius, y, angle, 0.0)
    box(m, "W_Rural_Rust", (0.05, 0.09, 0.05), p + n * 0.012, 0.006, (0.75, 0.72, 0.70), tag="strap")


def pole(name, seed, tone, low, lean, kind, arm, tarred=1.0, wooden=False, box_=False, earth=True, checks=6, r=(0.158, 0.112), tags=(), corner=False, dead=False):
    rng = np.random.default_rng(seed)
    m = Mesh(name)
    axis, radius = pole_shaft(m, rng, tone, low, lean, tarred, checks, r)
    crossarm(m, rng, arm, wooden)
    for z in (-ACROSS, 0.0, ACROSS):
        insulator(m, (0, WIRE_Y, z), kind, rng)
    if earth:
        ground_wire(m, rng, axis, radius, 3.6)
    if box_:
        transformer(m, rng, axis, radius)
    if corner:
        second_arm(m, rng, arm, kind, wooden)
    if dead:
        strain(m, rng, arm)
        guy_band(m, axis, radius, 8.95, np.pi)
    for y, angle, what, scale, tilt in tags:
        tag_on(m, rng, axis, radius, y, angle, what, scale, tilt)
    # Old staples and nails of forgotten notices, at the height a man reaches.
    for _ in range(14):
        q, n = on_pole(axis, radius, rng.uniform(1.1, 2.1), rng.uniform(0, TAU), 0.0)
        bolt(m, q, n, 0.008, "nail", c=(0.4, 0.34, 0.32))
    m.bake_ao(cell=0.03, reach=0.45, strength=0.6, floor=0.4)
    write_glb(os.path.join(ROOT, "poles", name + ".glb"), m)


POLES = {
    # Butt-treated cedar gone silver above; an old, black, creosoted one with glass; the transformer's; a brown one with a new arm.
    "pole_1": dict(seed=301, tone=(0.60, 0.50, 0.41), low=(0.20, 0.155, 0.12), lean=(0.006, 0.010), kind="brown", arm=(0.62, 0.55, 0.47), tarred=0.75, tags=((2.05, 1.45, "tag_a", 1.0, 0.03), (1.72, -1.7, "tag_b", 1.0, -0.02))),
    "pole_2": dict(seed=302, tone=(0.42, 0.33, 0.255), low=(0.15, 0.115, 0.09), lean=(-0.016, 0.029), kind="glass", arm=(0.50, 0.46, 0.41), tarred=1.0, wooden=True, checks=8, r=(0.166, 0.118), tags=((2.2, 1.7, "tag_b", 1.1, 0.08),)),
    "pole_3": dict(seed=303, tone=(0.52, 0.42, 0.32), low=(0.19, 0.145, 0.11), lean=(-0.008, -0.013), kind="grey", arm=(0.58, 0.50, 0.41), tarred=0.9, box_=True, r=(0.168, 0.122), tags=((2.3, -1.5, "tag_a", 1.0, 0.0), (2.12, -1.5, "tag_b", 0.9, 0.05))),
    "pole_4": dict(seed=304, tone=(0.55, 0.40, 0.27), low=(0.24, 0.17, 0.115), lean=(0.012, -0.030), kind="brown", arm=(0.88, 0.70, 0.47), tarred=0.55, checks=5, r=(0.152, 0.108), tags=((1.95, 1.5, "tag_a", 1.0, -0.05),)),
}
# The corner's and the last one: made like the four above, drawn from generators of their own.
POLES["pole_5"] = dict(seed=305, tone=(0.50, 0.41, 0.33), low=(0.18, 0.14, 0.11), lean=(-0.010, 0.006), kind="brown", arm=(0.56, 0.49, 0.42), tarred=0.85, corner=True, r=(0.166, 0.118), tags=((2.1, 0.4, "tag_a", 1.0, 0.02),))
POLES["pole_6"] = dict(seed=306, tone=(0.57, 0.47, 0.37), low=(0.20, 0.15, 0.115), lean=(-0.012, 0.004), kind="grey", arm=(0.60, 0.52, 0.44), tarred=0.9, box_=True, dead=True, r=(0.168, 0.122), tags=((2.2, -1.2, "tag_b", 1.0, 0.04),))


# ---- what a farm hangs on the line ------------------------------------------------------------------------------------------------

def conduit(m, rng, line, top, side, box_at):
    """A riser: line(y) the pipe's middle, side the way out from the wall or the pole. Its weatherhead, and a meter with its box at a man's height."""
    ys = np.linspace(box_at + 0.2, top, 30)
    dirty = 1 + 0.12 * noise(np.stack([ys, 0 * ys], 1), 0.9, 3, 3)
    tube(m, "W_Rural_Paint", np.array([line(y) for y in ys]), 0.027, 12, np.array([0.40, 0.41, 0.42]) * dirty[:, None], tag="riser")
    lathe(m, "W_Rural_Paint", [(0.030, -0.06), (0.040, 0.0), (0.052, 0.05), (0.048, 0.11), (0.020, 0.135), (0.0005, 0.137)], 14, line(top), c=(0.42, 0.43, 0.44), tag="weatherhead")
    t = unit(np.cross(side, (0, 1, 0)))
    for k in (-1, 0, 1):              # the three leads bend out of it down to the cable
        q = line(top) + np.array([0, 0.045, 0]) + t * 0.018 * k
        tube(m, "W_Rural_Paint", curve([q, q + side * 0.10 + (0, 0.02, 0), q + side * 0.17 + (0, -0.12, 0), q + side * (0.15 + 0.01 * k) + (0, -0.24, 0), line(top - 0.17) + side * 0.09], step=0.02), 0.006, 6, (0.04, 0.04, 0.04), tag="lead")
    q = line(top - 0.18)
    box(m, "W_Rural_Rust", (0.05, 0.06, 0.05), q + side * 0.045, 0.006, (0.75, 0.72, 0.70), tag="clevis")
    lathe(m, "W_Rural_Glaze", [(0.012, -0.03), (0.034, -0.028), (0.026, -0.008), (0.026, 0.008), (0.034, 0.028), (0.012, 0.03)], 14, q + side * 0.09, c=BROWN_GLAZE, tag="spool")
    q = line(box_at) + side * 0.045
    rot = np.stack([t, (0, 1, 0), np.cross(t, (0, 1, 0))], 1)
    box(m, "W_Rural_Paint", (0.27, 0.42, 0.13), q, 0.008, (0.46, 0.47, 0.47), matrix=rot, cells=0.05, tag="meterbox")
    f = q + side * 0.065 + (0, 0.07, 0)
    lathe(m, "W_Rural_Paint", [(0.092, -0.01), (0.092, 0.022), (0.084, 0.028)], 24, f, side, c=0.5, hard=(1,), tag="meterring")
    lathe(m, "W_Rural_Glass", [(0.084, 0.02), (0.080, 0.07), (0.064, 0.098), (0.0005, 0.108)], 24, f, side, c=(0.10, 0.11, 0.11), tag="meter")


def yard_pole(name, seed, tone, low, lean, r):
    """A farm's own pole, 7.6 m high, its shaft in the origin: it takes the cable from the line and hands it on, and the yard light hangs on it."""
    rng = np.random.default_rng(seed)
    part = Mesh(name)
    axis, radius = pole_shaft(part, rng, tone, low, lean, 0.8, 5, r, crook=0.02, top=7.6)
    for y, angle in ((7.30, 0.3), (7.22, 3.3)):
        q, n = on_pole(axis, radius, y, angle, 0.0)
        box(part, "W_Rural_Rust", (0.04, 0.12, 0.04), q + n * 0.012, 0.005, (0.75, 0.72, 0.70), tag="clevis")
        lathe(part, "W_Rural_Glaze", [(0.012, -0.03), (0.034, -0.028), (0.026, -0.008), (0.026, 0.008), (0.034, 0.028), (0.012, 0.03)], 14, q + n * 0.055, c=GREY_GLAZE, tag="spool")
    out = np.array([np.cos(2.0), 0, np.sin(2.0)])
    conduit(part, rng, lambda y: on_pole(axis, radius, y, 2.0, 0.030)[0], 6.9, out, 1.6)
    ys = np.linspace(-0.15, 1.45, 12)
    tube(part, "W_Rural_Paint", np.array([on_pole(axis, radius, y, 2.0, 0.030)[0] for y in ys]), 0.027, 12, (0.36, 0.36, 0.36), tag="riser")
    for _ in range(9):
        q, n = on_pole(axis, radius, rng.uniform(1.1, 2.1), rng.uniform(0, TAU), 0.0)
        bolt(part, q, n, 0.008, "nail", c=(0.4, 0.34, 0.32))
    m = part.moved(matrix(np.eye(3), (ARM[0] / 2 + r[1] - 0.006, 0, 0)))
    m.name = name
    m.bake_ao(cell=0.03, reach=0.45, strength=0.6, floor=0.4)
    write_glb(os.path.join(ROOT, "poles", name + ".glb"), m)


def service_mast(name, top, seed):
    """The pipe up a wall that takes the cable: its middle in the origin, the wall 0.07 m behind it (-z), the weatherhead at top."""
    rng = np.random.default_rng(seed)
    m = Mesh(name)
    lean = rng.uniform(-0.012, 0.012)
    line = lambda y: np.array([lean * (y - 1.5), y, 0.0])
    conduit(m, rng, line, top, np.array([0, 0, 1.0]), 1.55)
    box(m, "W_Rural_Wood", (0.34, 0.60, 0.03), (0, 1.56, -0.055), 0.004, (0.5, 0.45, 0.4), tag="board")
    for y in np.arange(2.3, top - 0.4, 0.95):
        a = np.linspace(-0.4, np.pi + 0.4, 12)
        q = line(y)
        tube(m, "W_Rural_Rust", np.stack([q[0] + 0.031 * np.cos(a), y + 0 * a, 0.031 * np.sin(a)], 1), 0.0035, 5, (0.8, 0.78, 0.76), tag="strap")
    tube(m, "W_Rural_Paint", [line(-0.1), line(1.36)], 0.020, 10, (0.36, 0.36, 0.36), tag="riser")
    m.bake_ao(cell=0.02, reach=0.2, strength=0.6, floor=0.4)
    write_glb(os.path.join(ROOT, "poles", name + ".glb"), m)


def guy_anchor(name="guy_anchor", slope=55.0):
    """An anchor's rod where it leaves the ground, its eye and the yellow sleeve over the wire's foot, faded and scuffed by cattle: x towards the pole, rising by the slope the wire has."""
    m = Mesh(name)
    d = np.array([np.cos(np.radians(slope)), np.sin(np.radians(slope)), 0])
    tube(m, "W_Rural_Rust", [d * -0.25, d * 0.20], 0.010, 8, (0.7, 0.66, 0.62), tag="rod")
    a = np.linspace(0, TAU, 17)
    s = np.array([-d[1], d[0], 0])
    tube(m, "W_Rural_Rust", d * 0.225 + (d * np.cos(a)[:, None] + s * np.sin(a)[:, None]) * 0.028, 0.008, 6, (0.7, 0.66, 0.62), caps=False, tag="rod")
    f = np.linspace(0.30, 2.60, 40)
    n = 13
    b = np.linspace(-2.2, 2.2, n)     # a split sleeve, open below
    up, side = s, np.array([0, 0, 1.0])
    sec = np.array([d * t + 0.026 * (up * np.cos(b)[:, None] + side * np.sin(b)[:, None]) for t in f])
    p = sec.reshape(-1, 3)
    c = np.tile(np.array([0.72, 0.50, 0.075]), (len(p), 1)) * (1 + 0.10 * noise(p, (3, 3, 3), 71, 2))[:, None]
    c = mix(c, np.array([0.74, 0.62, 0.34]), 0.45 * smooth(-0.2, 0.6, noise(p, (5, 1.2, 5), 72, 3)))        # bleached
    c = mix(c, np.array([0.16, 0.13, 0.10]), 0.6 * smooth(0.35, 0.8, noise(p, (30, 14, 30), 73, 2)) * smooth(1.9, 0.6, p[:, 1]))
    loft(m, "W_Rural_Paint", sec, dusty(np.clip(c, 0, 1), p, 74, 0.6, 0.4).reshape(40, n, 3), close=False, caps=False, tag="sleeve")
    loft(m, "W_Rural_Paint", sec[:, ::-1] - 0.0, np.clip(c * 0.45, 0, 1).reshape(40, n, 3)[:, ::-1], close=False, caps=False, tag="sleeve")
    write_glb(os.path.join(ROOT, "poles", name + ".glb"), m)


def yard_lamp(name="yard_lamp", seed=331):
    """The light every ranch has, burning from dusk to dawn: a pipe arm from its plate at z = 0 (a pole or a wall), the spun head with the switch that sees the daylight on top, a ribbed lens gone yellow, 1.05 m out and 6.3 to
    6.5 m up: there the game lights it (GLP.YardLamp in GlpGame.cpp)."""
    m = Mesh(name)
    zinc = np.array([0.42, 0.43, 0.43])
    box(m, "W_Rural_Paint", (0.10, 0.20, 0.10), (0, 6.36, -0.035), 0.004, zinc * 0.9, tag="plate")
    for y in (6.30, 6.42):
        bolt(m, (0.03, y, 0.016), (0, 0, 1), 0.018)
    pipe = curve([(0, 6.34, 0.0), (0, 6.42, 0.16), (0, 6.58, 0.45), (0, 6.655, 0.75), (0, 6.665, 0.96)], step=0.04)
    tube(m, "W_Rural_Paint", pipe, 0.0205, 12, zinc * (1 + 0.15 * noise(pipe, 5.0, 81, 2))[:, None], tag="pipe")
    at = (0, 0, 1.05)
    lathe(m, "W_Rural_Paint", [(0.170, 6.500), (0.178, 6.503), (0.176, 6.515), (0.135, 6.560), (0.112, 6.580), (0.108, 6.690), (0.100, 6.735), (0.060, 6.752), (0.045, 6.753)], 32, at, c=(0.62, 0.63, 0.63), hard=(4,), tag="head")
    lathe(m, "W_Rural_Paint", [(0.043, 6.752), (0.043, 6.800), (0.036, 6.815), (0.0005, 6.818)], 18, at, c=(0.10, 0.12, 0.16), hard=(1,), tag="eye")
    lathe(m, "W_Rural_Paint", [(0.170, 6.501), (0.110, 6.545), (0.0005, 6.56)], 32, at, c=(0.55, 0.55, 0.53), tag="inside")
    ribs = [(0.158 - 0.030 * k / 16 + (0.004 if k % 2 else 0.0), 6.500 - 0.185 * k / 16) for k in range(17)]
    lathe(m, "W_Rural_Glass", ribs[::-1], 40, at, c=(0.60, 0.585, 0.50), tag="lens")
    lathe(m, "W_Rural_Glass", [(r_ - 0.006, y) for r_, y in ribs], 40, at, c=(0.45, 0.44, 0.38), tag="lens")
    m.bake_ao(cell=0.012, reach=0.12, strength=0.5, floor=0.5, only=("W_Rural_Paint",))
    write_glb(os.path.join(ROOT, "poles", name + ".glb"), m)


YARD = {
    "yard_pole_1": lambda n: yard_pole(n, 311, (0.58, 0.49, 0.40), (0.22, 0.17, 0.13), (0.014, -0.010), (0.118, 0.086)),
    "yard_pole_2": lambda n: yard_pole(n, 312, (0.50, 0.44, 0.38), (0.26, 0.20, 0.155), (-0.022, 0.012), (0.112, 0.080)),
    "service_mast_1": lambda n: service_mast(n, 5.2, 321),
    "service_mast_2": lambda n: service_mast(n, 6.5, 322),
    "guy_anchor": lambda n: guy_anchor(n),
    "yard_lamp": lambda n: yard_lamp(n),
}


def wire(name="wire_1m", radius=0.0075, colour=(0.30, 0.305, 0.31)):
    """A metre of conductor along y, dull aluminium, six sides: nobody comes nearer than eight metres. Its material (wire.hlsl) keeps it from being drawn thinner than a pixel, and it is
    no Nanite mesh: from the strands' ridges Nanite kept a few slivers afar, blown up to hold their area, and the line fell apart into dashes."""
    m = Mesh(name)
    k = 6
    a = np.arange(k) * TAU / k
    sec = np.stack([np.stack([radius * np.cos(a), np.full(k, y), radius * np.sin(a)], 1) for y in (-0.5, 0.5)])
    loft(m, "W_Rural_Wire", sec, colour, flip=True, caps=False)
    write_glb(os.path.join(ROOT, "poles", f"{name}.glb"), m)


# ---- delineators -------------------------------------------------------------------------------------------------------------------

def dusty(c, p, seed, amount=0.7, high=0.45):
    """Road dust thrown up from below, streaked by rain."""
    f = noise(p, (18, 2.5, 18), seed, 3)
    k = np.clip((1 - smooth(0.0, high, p[:, 1])) * amount + 0.20 * smooth(0.2, 0.9, f), 0, 0.92)
    return mix(c, np.array([0.33, 0.245, 0.17]), k)


def flexible(name, seed, lean, bend, twist, colour="#e9e6da", scuffs=1.0, band=False, round_=False):
    """A flat, slightly curved plastic post (the kind that stands up again after a car has gone over it)."""
    rng = np.random.default_rng(seed)
    m = Mesh(name)
    ys = np.linspace(-0.10, 1.05, 60)
    xs = np.linspace(-0.047, 0.047, 13)
    t = 0.0042
    sec, col = [], []
    f = np.clip(ys / 1.05, 0, 1)
    # Leant over by wind and mowers: the bow grows with height.
    dz = -bend * f ** 2.2
    dx = np.tan(np.radians(lean)) * ys
    for i, y in enumerate(ys):
        w = 1.0 if y < 1.0 else np.sqrt(max(0.05, 1 - ((y - 1.0) / 0.052) ** 2))
        arch = 0.011 * (1 - (xs / 0.047) ** 2)
        a = np.radians(twist) * f[i]
        front = np.stack([xs * w, np.zeros(13), -arch], 1)
        back = np.stack([xs[::-1] * w, np.zeros(13), -arch[::-1] + t], 1)
        ring = np.concatenate([front, back])
        ring = np.stack([ring[:, 0] * np.cos(a) - ring[:, 2] * np.sin(a) + dx[i], np.full(26, y), ring[:, 0] * np.sin(a) + ring[:, 2] * np.cos(a) + dz[i]], 1)
        sec.append(ring)
    sec = np.array(sec)
    p = sec.reshape(-1, 3)
    c = np.tile(lin(colour) / 0.80, (len(p), 1)) * (1 + 0.05 * noise(p, (9, 1.5, 9), seed, 2))[:, None]
    # Black rubber where tyres and blades have hit it; chalk lines of the folds.
    for _ in range(int(5 * scuffs)):
        y0, h, x0 = rng.uniform(0.12, 0.75), rng.uniform(0.01, 0.05), rng.uniform(-0.03, 0.03)
        d = np.exp(-((p[:, 1] - y0 - 0.4 * (p[:, 0] - x0)) / h) ** 2) * smooth(-0.1, 0.5, noise(p, (60, 25, 60), seed + 3, 2))
        c = mix(c, np.array([0.05, 0.05, 0.05]), 0.75 * d)
    if band:
        c = np.where(((p[:, 1] > 0.80) & (p[:, 1] < 0.985))[:, None], np.array([0.05, 0.05, 0.055]), c)
    c = dusty(np.clip(c, 0, 1), p, seed + 5)
    loft(m, "W_Rural_Paint", sec, c.reshape(60, 26, 3), hard=(0, 12, 13, 25), flip=True, tag="post")
    i = int(np.argmin(np.abs(ys - 0.91)))
    tilt = np.arctan2(dz[i + 2] - dz[i - 2], ys[i + 2] - ys[i - 2])
    centre = np.array([dx[i], ys[i], dz[i] - 0.0128])
    r = rotation((1, 0, 0), np.degrees(tilt)) @ rotation((0, 1, 0), -twist * f[i])
    reflector(m, centre, r, 0.076, 0.098, 0.03 if not round_ else 0)
    m.bake_ao(cell=0.012, reach=0.15, strength=0.6, floor=0.5, only=("W_Rural_Paint",))
    write_glb(os.path.join(ROOT, "delineators", name + ".glb"), m)


def reflector(m, centre, r, w, h, arch=0.0):
    """The sheeting or button: a thin plate whose face looks along the frame's -z."""
    if arch:
        a, b = np.meshgrid(np.linspace(-0.5, 0.5, 9), np.linspace(-0.5, 0.5, 5), indexing="ij")
        q = np.stack([a * w, b * h, 0.011 * (2 * a * w / 0.094) ** 2 - 0.0008], -1).reshape(-1, 3)
        m.add("W_Rural_Reflector", q @ r.T + centre, grid_faces(9, 5), None, np.stack([a * w, b * h], -1).reshape(-1, 2) / 0.05, 1.0, tag="reflector")
    else:
        part = Mesh()
        lathe(part, "W_Rural_Reflector", [(w / 2, 0), (w / 2, 0.006), (w / 2 - 0.004, 0.0085), (0.0005, 0.0095)], 28, (0, 0, 0), (0, 0, -1), hard=(1,), tag="reflector")
        for b in part.blocks:
            b["uv"] = b["p"][:, :2] / 0.05
        m.merge(part.moved(matrix(r, centre)))


def channel(name, seed, lean, back, dent, painted=None):
    """A galvanised steel U-channel post with a reflector button on its plate: bent, rusted at the holes."""
    rng = np.random.default_rng(seed)
    m = Mesh(name)
    ys = np.linspace(-0.12, 1.05, 80)
    t = 0.0034
    outer = np.array([(-0.040, 0.0), (-0.023, 0.0), (-0.015, 0.024), (0.015, 0.024), (0.023, 0.0), (0.040, 0.0)])
    inner = outer[::-1] + np.array([(0, t), (0.0015, t), (0.0015, t), (-0.0015, t), (-0.0015, t), (0, t)])
    ring = np.concatenate([outer, inner])
    f = np.clip(ys / 1.05, 0, 1)
    kink = dent * np.exp(-((ys - 0.46) / 0.10) ** 2)
    dx = np.tan(np.radians(lean)) * ys + 0.6 * kink
    dz = np.tan(np.radians(back)) * ys * (0.5 + 0.5 * f) + kink * 0.8
    sec = np.stack([np.stack([ring[:, 0] * (1 + 2.5 * k) + a, np.full(12, y), ring[:, 1] * (1 - 5 * k) + b - 0.010], 1) for y, a, b, k in zip(ys, dx, dz, kink)])
    p = sec.reshape(-1, 3)
    base = np.array([0.46, 0.47, 0.47]) if painted is None else lin(painted) / 0.80
    c = base * (1 + 0.12 * noise(p, (25, 3, 25), seed, 3))[:, None]
    rusty = smooth(0.30, 0.75, noise(p, (30, 7, 30), seed + 1, 3) + 0.55 * (np.abs(p[:, 1] - 0.46) < 0.06))
    c = mix(c, np.array([0.24, 0.115, 0.06]), rusty)
    c = dusty(np.clip(c, 0, 1), p, seed + 2, 0.6, 0.35)
    loft(m, "W_Rural_Paint", sec, c.reshape(80, 12, 3), hard="all", flip=True, tag="post")
    # The holes punched every inch: dark discs on the web.
    for y in np.arange(0.06, 1.03, 0.0508):
        x, z = np.interp(y, ys, dx), np.interp(y, ys, dz)
        for s, off in ((1, 0.0278), (-1, 0.0238)):
            lathe(m, "W_Rural_Rust", [(0.0052, 0.0), (0.0005, 0.0004)], 9, (x, y, z - 0.010 + (0.024 + t if s > 0 else 0.024)), (0, 0, s), c=(0.10, 0.08, 0.07), tag="hole")
    i = int(np.argmin(np.abs(ys - 0.91)))
    centre = np.array([dx[i], ys[i], dz[i] - 0.012])
    r = rotation((1, 0, 0), np.degrees(np.arctan2(dz[i + 2] - dz[i - 2], ys[i + 2] - ys[i - 2]))) @ rotation((0, 0, 1), rng.uniform(-4, 4))
    # An aluminium plate, its corners rounded, one of them bent.
    a, b = np.meshgrid(np.linspace(-0.5, 0.5, 9), np.linspace(-0.5, 0.5, 11), indexing="ij")
    w, h = 0.095, 0.125
    q = np.stack([a * w, b * h, -0.0012 + 0.010 * np.clip(a + b - 0.62, 0, 1) * 2], -1)
    for sgn, dd in ((1, 0.0), (-1, 0.0014)):
        qq = q.copy(); qq[..., 2] += dd
        cc = np.array([0.52, 0.52, 0.51]) * (1 + 0.15 * noise(q.reshape(-1, 3), 22, seed + 4, 3))[:, None]
        m.add("W_Rural_Paint", qq.reshape(-1, 3) @ r.T + centre, grid_faces(9, 11, flip=sgn < 0), None, np.stack([a * w, b * h], -1).reshape(-1, 2), dusty(cc, qq.reshape(-1, 3) + (0, 0.5, 0), seed), tag="plate")
    reflector(m, centre + r @ np.array([0, 0.008, -0.0014]), r, 0.080, 0.080)
    for s in (-1, 1):
        bolt(m, centre + r @ np.array([0, s * 0.052, -0.0014]), r @ np.array([0, 0, -1.0]), 0.010, "hex", c=(0.8, 0.75, 0.7))
    m.bake_ao(cell=0.010, reach=0.12, strength=0.7, floor=0.4, only=("W_Rural_Paint", "W_Rural_Rust"))
    write_glb(os.path.join(ROOT, "delineators", name + ".glb"), m)


DELINEATORS = {
    "delineator_1": lambda n: flexible(n, 401, 1.5, 0.010, 3, scuffs=1.0),
    "delineator_2": lambda n: channel(n, 402, -2.0, 1.5, 0.0),
    "delineator_3": lambda n: flexible(n, 403, -4.5, 0.075, -8, scuffs=2.2),
    "delineator_4": lambda n: channel(n, 404, 5.0, -3.0, 0.030),
    "delineator_5": lambda n: flexible(n, 405, 2.5, 0.030, 6, colour="#d9d5c6", scuffs=1.4, band=True),
    "delineator_6": lambda n: channel(n, 406, 1.0, 4.0, 0.012, painted="#5d6a4e"),
}

if __name__ == "__main__":
    wanted = sys.argv[1:]
    print("poles, delineators")
    for name, spec in POLES.items():
        if not wanted or name in wanted:
            pole(name, **spec)
    for name, make in YARD.items():
        if not wanted or name in wanted:
            make(name)
    if not wanted or "wire_1m" in wanted:
        wire()
    for name, make in DELINEATORS.items():
        if not wanted or name in wanted:
            make(name)
