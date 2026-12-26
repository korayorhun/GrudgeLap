"""The two fences of the ranch country: Import/World/Rural/fences/*.glb. Usage: python rural_fences.py [name ...]

Buck-and-rail (fence_buck_1..6, _broken, _end) and post-and-wire (fence_wire_1..8, _broken, _end). Every panel is made in the frame
of the game's own bay (game/src/FenceBuilder.cs, Instanced-8): x along the fence from 0 to 3 m, y up, z across; its support stands
at x = 0 and its rails or wires end at x = 3 in the very places where the next panel's begin, so that any variant follows any other.
An _end piece closes a run: placed where the next panel would have stood."""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rural_lib import ROOT, TAU, Mesh, blades, bolt, box, curve, grid_faces, lathe, lin, log, loft, matrix, mix, noise, plank, rotation, smooth, tube, unit, write_glb

OUT = os.path.join(ROOT, "fences")
# Timber tones, multipliers of the scan (its mean albedo is 0.39): from the photographs of Mormon Row's corrals and the park's fences.
SILVER, PALE, TAN, BROWN, DARK = (0.60, 0.60, 0.60), (0.80, 0.79, 0.77), (0.72, 0.60, 0.45), (0.47, 0.42, 0.36), (0.34, 0.325, 0.31)
# The rails of one fence have stood the same years in the same sun: one tone for them all, but for a newer one here and there. With six tones by turns every line would break into light and dark
# dashes three metres long, and seen along its length the fence would be a plait or a stone wall.
RAIL = (0.70, 0.692, 0.67)

# ---- buck and rail -----------------------------------------------------------------------------------------------------------

# A leg's axis in the plane across the fence: its foot 0.62 m off the line and 0.12 m in the ground, its top past the crossing.
LEAN = 0.98 / 1.65                                    # metres across for a metre up
FACE = 0.058                                          # from the leg's axis to the face the rails lie on
OUTWARD = np.array([0, LEAN, -1.0]) / np.hypot(LEAN, 1)   # that face's normal, for the leg whose foot is on the -z side


def leg_z(h):
    return -0.62 + (h + 0.1) * LEAN


# Where the rails cross a buck. side -1: on the outer face of the leg with its foot at -z, +1: the other leg's. Two rails lap at every
# buck: `start` is the height on the leg of the rail that begins there, `end` of the one that ends there, outside the first. Both come to lie at
# one height and are hewn flat where they meet (hew). Nailed one above the other, each bay climbed ten centimetres and fell back at the next buck,
# and a fence seen along its length was a braided rope; in photographs its rails are straight lines from buck to buck.
SLOTS = [dict(kind="top", start=1.200, end=1.200), dict(side=-1, start=0.300, end=0.285), dict(side=-1, start=0.545, end=0.530),
         dict(side=-1, start=0.795, end=0.780), dict(side=1, start=0.430, end=0.415)]
LAP = 0.128                                           # from the leg's axis to the flat in which two lapped rails meet
APART = 0.014                                         # from that flat to the axis of the outer rail; the top rails lie this far to either side of the line


def slot(k, which, r):
    """The rail's axis at a buck: (y, z)."""
    s = SLOTS[k]
    if s.get("kind") == "top":
        return np.array([s[which] + (r - 0.05) * 0.8, APART if which == "start" else -APART])
    h = s[which]
    y, z = np.array([h, leg_z(h)]) + OUTWARD[1:] * (FACE + r if which == "start" else LAP + APART)
    return np.array([y, z if s["side"] < 0 else -z])


def hew(blocks, k, which):
    """Takes off what a rail's end has beyond the flat it shares with the rail it laps, and lets the cut run out along the rail."""
    side = SLOTS[k].get("side")
    n = np.array([0, 0, -1.0]) if side is None else np.array([0, OUTWARD[1], OUTWARD[2] * (1 if side < 0 else -1)])
    flat = 0.0 if side is None else LAP + n @ np.array([0, 0, leg_z(0.0) * (1 if side < 0 else -1)])
    out = 1.0 if which == "start" else -1.0           # the wood that goes: the inner rail's outer side, the outer rail's inner side
    for b in blocks:
        x = b["p"][:, 0]
        run = 0.35 * np.clip(x - 0.26 if which == "start" else 2.76 - x, 0, None)
        cut = np.clip((b["p"] @ n - flat) * out - run, 0, None)
        b["p"] = b["p"] - n * (cut * out)[:, None]
        b["n"] = np.where((cut > 0.002)[:, None], n * out, b["n"])


def nail(m, at, normal, rng):
    bolt(m, np.asarray(at) + unit(normal) * 0.001, normal, 0.013, "nail", c=(0.55, 0.45, 0.42))


def stain(m, spots, reach=0.10, width=0.012, strength=0.55):
    """Iron stains the wood black under every nail: spots (x, y, z)."""
    for b in m.blocks:
        if b["m"] != "W_Rural_Wood":
            continue
        for s in spots:
            d = b["p"] - s
            w = np.exp(-((d[:, 0] ** 2 + 0.3 * d[:, 2] ** 2) / width ** 2)) * np.where(d[:, 1] > 0, np.exp(-(d[:, 1] / 0.012) ** 2), np.clip(1 + d[:, 1] / reach, 0, 1))
            b["c"][:, :3] *= mix(np.ones(3), np.array([0.42, 0.42, 0.46]), strength * w)


def buck(m, rng, tones=(BROWN, BROWN), bark=(0.35, 0.2), lean=0.0, at=0.0, twist=0.0):
    """Two crossed legs, side by side at the crossing and spiked together."""
    spots = []
    part = Mesh()
    for i, side in enumerate((-1, 1)):
        x = at + (0.045 if i == 0 else -0.045)
        r0, r1 = rng.uniform(0.060, 0.070), rng.uniform(0.044, 0.052)
        hs = np.array([-0.14, 0.15, 0.5, 0.95, 1.25, 1.42 + rng.uniform(-0.07, 0.07)])
        pts = []
        dx0, dx1 = rng.normal(0, 0.035), rng.normal(0, 0.05) + lean
        for h in hs:
            f = (h + 0.14) / 1.7
            r = r0 + (r1 - r0) * f
            y, z = np.array([h, leg_z(h)]) + OUTWARD[1:] * (FACE - r)
            pts.append((x + dx0 * (1 - f) * (1 - f) + dx1 * f * f * f + 0.012 * np.sin(5 * f + i * 2), y, z if side < 0 else -z))
        log(part, pts, r0, r1, rng, sides=20, checks=2, knots=0.9, tone=np.array(tones[i]) * rng.uniform(0.92, 1.08), bark=bark[i], ends=("saw", "saw" if rng.random() < 0.7 else "chop"), ground=0.0, lumps=0.07)
    cross = -0.1 + 0.62 / LEAN
    for s in (-1, 1):
        p = (at + s * 0.10, cross + s * 0.012, 0.012 * s)
        bolt(part, p, (s, 0, 0), 0.020, "hex", c=(0.5, 0.42, 0.40))
        spots.append(p)
    stain(part, spots)
    m.merge(part if not twist else part.moved(matrix(rotation((0, 0, 1), twist))))


def rail(m, rng, k, tone, r=(0.055, 0.044), flat=None, bark=0.0, sag=0.01, over=(0.12, 0.12), bow=0.01, drop=None, ends=("saw", "saw"), nails=True, stop=None):
    """The rail of slot k from this panel's buck to the next. drop: where its far end has come down to, (y, z). stop: it ends broken there (x)."""
    r0, r1 = r
    a, b = slot(k, "start", r0), slot(k, "end", r1)
    if drop is not None:
        b = np.asarray(drop, float)
    xs = np.array([-over[0], 0.0, 0.7, 1.5, 2.3, 3.0, 3.0 + over[1]])
    if stop:
        xs = np.array([-over[0], 0.0, stop * 0.3, stop * 0.6, stop * 0.85, stop])
    f = xs / 3.0
    y = a[0] + (b[0] - a[0]) * f
    z = a[1] + (b[1] - a[1]) * f
    belly = np.clip(4 * f * (1 - f), -0.2, 1)
    y = y - sag * belly
    z = z + bow * belly * np.sign(z.mean() if abs(z.mean()) > 0.02 else rng.normal())
    pts = np.stack([xs, y + rng.normal(0, 0.004, len(xs)) * (belly > 0.1), z + rng.normal(0, 0.006, len(xs)) * (belly > 0.1)], 1)
    made = len(m.blocks)
    log(m, pts, r0, r1, rng, sides=18, step=0.032, checks=int(rng.integers(1, 3)), knots=1.0, tone=np.array(tone) * rng.uniform(0.93, 1.07), bark=bark, flat=flat, ends=ends, lumps=0.05, spiral=rng.normal(0, 0.25), ground=0.0 if drop is not None else None)
    hew(m.blocks[made:], k, "start")
    if drop is None and not stop:
        hew(m.blocks[made:], k, "end")
    if nails:
        spots = []
        for x, p, rr, there in ((0.045, a, r0, True), (3.045, b, r1, drop is None and not stop)):
            if not there:
                continue
            side = SLOTS[k].get("side")
            n = np.array([0, 1.0, 0]) if side is None else np.array([0, OUTWARD[1], OUTWARD[2] * (1 if side < 0 else -1)])
            q = np.array([x + rng.normal(0, 0.012), *p]) + n * (rr * 0.98 if side is None or x > 1 else min(rr * 0.98, LAP - FACE - rr))
            nail(m, q, n, rng)
            spots.append(q)
        stain(m, spots)


def split(rng, k):
    """A split face, turned outwards or up."""
    side = SLOTS[k].get("side", 0)
    return (rng.uniform(0.2, 0.9) if side == 0 else (np.pi * 0.0 + rng.uniform(-0.5, 0.5)), rng.uniform(0.25, 0.55))


def rail_flat(side_out, rng):
    """The angle of log()'s section that faces outwards. The rail runs along +x: its side vector is +z and its up vector is +y."""
    return (0.0 if side_out > 0 else np.pi) + (0.45 if side_out > 0 else -0.45) + rng.uniform(-0.35, 0.35), rng.uniform(0.22, 0.5)


def buck_panel(name, seed, spec):
    rng = np.random.default_rng(seed)
    m = Mesh(name)
    buck(m, rng, spec.get("tones", (BROWN, DARK)), spec.get("bark", (0.4, 0.25)), spec.get("lean", 0.0), twist=spec.get("twist", 0))
    for k, r in enumerate(spec["rails"]):
        if r is None:
            continue
        r = dict(r)
        side = SLOTS[k].get("side", rng.choice([-1, 1]))
        if r.pop("split", False):
            r["flat"] = rail_flat(side, rng)
            r.setdefault("r", (0.066, 0.055))
        rail(m, rng, k, **r)
    spec.get("extra", lambda m, rng: None)(m, rng)
    m.bake_ao(cell=0.014, reach=0.35, strength=0.75, floor=0.35)
    write_glb(os.path.join(OUT, name + ".glb"), m)


def broken_extra(m, rng):
    # The other half of the top rail lies in the grass, a splintered end up.
    log(m, [(1.75, 0.10, 0.34), (2.3, 0.055, 0.46), (3.05, 0.045, 0.52), (3.4, 0.04, 0.50)], 0.050, 0.043, rng, sides=18, checks=2, tone=RAIL, ends=("broken", "saw"), ground=0.0)
    log(m, [(0.9, 0.04, -0.95), (1.4, 0.05, -0.90), (1.95, 0.04, -0.99)], 0.032, 0.026, rng, sides=12, checks=1, tone=RAIL, ends=("broken", "broken"), ground=0.0)


def end_extra(m, rng):
    # A prop against the last buck, and a flat stone it stands on.
    log(m, [(-0.02, 1.33, 0.09), (0.55, 0.72, 0.16), (1.25, -0.10, 0.22)], 0.046, 0.055, rng, sides=18, checks=2, tone=RAIL, bark=0.12, ground=0.0, ends=("saw", "saw"))


BUCKS = {
    # Four rails in every sound bay, none in the last slot: what one bay has and the next lacks is a dash in a line again, and a fifth rail on the far side would close what one sees the grass through.
    # GlpRoadside.cpp knows which slots are empty (Rails).
    "fence_buck_1": (101, dict(tones=(BROWN, DARK), rails=[dict(tone=RAIL, r=(0.058, 0.045)), dict(tone=RAIL, split=True, sag=0.012), dict(tone=RAIL, bark=0.05), dict(tone=RAIL, sag=-0.006), None])),
    "fence_buck_2": (102, dict(tones=(DARK, BROWN), lean=0.05, rails=[dict(tone=RAIL, bark=0.07, sag=0.016), dict(tone=TAN, r=(0.052, 0.040)), dict(tone=RAIL, split=True), dict(tone=RAIL, sag=0.014, bow=0.016), None])),
    "fence_buck_3": (103, dict(tones=(BROWN, BROWN), bark=(0.6, 0.5), rails=[dict(tone=RAIL, bark=0.06, sag=0.008), dict(tone=RAIL, sag=0.010), dict(tone=RAIL, r=(0.060, 0.048), sag=0.022, bow=0.004), dict(tone=RAIL), None])),
    "fence_buck_4": (104, dict(tones=(DARK, DARK), lean=-0.06, rails=[dict(tone=RAIL, split=True, sag=0.014), dict(tone=RAIL, bark=0.08), dict(tone=RAIL, sag=0.018, bow=0.015), dict(tone=RAIL, split=True, sag=-0.008), None])),
    "fence_buck_5": (105, dict(tones=(BROWN, DARK), bark=(0.3, 0.1), rails=[dict(tone=RAIL, r=(0.052, 0.040), sag=0.018, bow=0.016), dict(tone=RAIL, sag=0.006), dict(tone=RAIL, bark=0.05, sag=-0.010), dict(tone=RAIL, split=True, sag=0.010), None])),
    "fence_buck_6": (106, dict(tones=(DARK, BROWN), bark=(0.1, 0.5), lean=0.03, rails=[dict(tone=RAIL, r=(0.062, 0.050), sag=0.006), dict(tone=RAIL, r=(0.050, 0.038), sag=0.016), dict(tone=RAIL, sag=0.012), dict(tone=RAIL, split=True, sag=0.013), None])),
    "fence_buck_broken": (107, dict(tones=(DARK, BROWN), lean=0.10, twist=-5, rails=[dict(tone=RAIL, stop=1.62, drop=(0.50, 0.24), sag=0.02, ends=("saw", "broken")), dict(tone=RAIL, sag=0.03), dict(tone=RAIL, bark=0.08, drop=(0.05, -0.66), over=(0.12, 0.05), sag=-0.02, bow=0),
                                                                                       dict(tone=RAIL, split=True, drop=(0.40, -0.44), over=(0.12, 0.16), sag=0.02), None], extra=broken_extra)),
    "fence_buck_end": (108, dict(tones=(BROWN, BROWN), bark=(0.3, 0.4), rails=[None] * 5, extra=end_extra)),
}

# ---- posts and barbed wire -----------------------------------------------------------------------------------------------------

STRANDS = (0.41, 0.66, 0.92, 1.17)      # heights of the wires, which run in the plane z = 0
WIRE_Z = 0.0


def strand(m, rng, path, tone=(0.62, 0.55, 0.52), barbs=True, radius=0.0017, pitch=0.075, step=0.0125, every=0.125):
    """Barbed wire along a path: two wires twisted round each other, a four-pointed barb every five inches."""
    q = curve(path, step=step)
    s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))])
    t = unit(np.gradient(q, axis=0))
    side = unit(np.cross(t, (0, 1, 0.001)))
    up = np.cross(side, t)
    turns = max(1, round(s[-1] / pitch))
    a = TAU * turns * s / s[-1]
    rust = 1 + 0.35 * noise(np.stack([s, 0 * s + rng.uniform(0, 99)], 1), 3.0, 5, 3)
    c = np.clip(np.asarray(tone)[None] * rust[:, None], 0, 1)
    for k in (0, np.pi):
        p = q + (side * np.cos(a + k)[:, None] + up * np.sin(a + k)[:, None]) * radius * 1.05
        tube(m, "W_Rural_Rust", p, radius, 5, c, caps=False, tag="wire")
    if not barbs:
        return
    for x in np.arange(every * 0.5, s[-1], every):
        i = int(np.searchsorted(s, x))
        if i < 2 or i > len(q) - 3:
            continue
        o, ax = q[i], t[i]
        u, v = side[i], up[i]
        spin = rng.uniform(0, TAU)
        # Two turns round the strand, then the four cut points standing off it.
        b = np.linspace(0, TAU * 1.75, 12)
        wrap = o + ax * np.linspace(-0.0045, 0.0045, 12)[:, None] + (u * np.cos(b + spin)[:, None] + v * np.sin(b + spin)[:, None]) * radius * 2.7
        tube(m, "W_Rural_Rust", wrap, 0.0012, 4, c[i], caps=False, tag="barb")
        for j in range(4):
            d = spin + j * TAU / 4 + rng.uniform(-0.35, 0.35)
            n = u * np.cos(d) + v * np.sin(d)
            root = o + n * radius * 1.5 + ax * (0.004 if j % 2 else -0.004)
            tube(m, "W_Rural_Rust", [root, root + n * 0.0075 + ax * rng.normal(0, 0.002), root + n * 0.0135 + ax * rng.normal(0, 0.004)], [0.0012, 0.0011, 0.0004], 4, c[i], caps=False, tag="barb")


def wires(m, rng, sags, tones=None, skip=()):
    """The four strands from the slots at x = 0 to those at x = 3, sagging by `sags` (m), a little uneven."""
    for k, y in enumerate(STRANDS):
        if k in skip:
            continue
        xs = np.linspace(0, 3, 9)
        f = xs / 3
        dip = sags[k] * 4 * f * (1 - f) + 0.004 * np.sin(np.pi * f) * noise(np.stack([xs, 0 * xs + rng.uniform(0, 99)], 1), 1.4, 3)
        z = WIRE_Z + 0.006 * np.sin(np.pi * f) * noise(np.stack([xs, 0 * xs + rng.uniform(0, 99)], 1), 1.1, 9)
        strand(m, rng, np.stack([xs, y - dip, z], 1), tone=(tones[k] if tones else (0.62, 0.55, 0.52)))


def staple(m, rng, x, y, r):
    """The staple that holds a wire on a wooden post, driven over it."""
    p = [(x - 0.002, y - 0.012, 0.012), (x - 0.002, y - 0.011, -0.0035), (x, y, -0.0065), (x + 0.002, y + 0.011, -0.0035), (x + 0.002, y + 0.012, 0.012)]
    tube(m, "W_Rural_Rust", curve(p, count=9), 0.0019, 5, (0.45, 0.36, 0.33), caps=False, tag="staple")


def wood_post(m, rng, height=1.42, r=(0.072, 0.058), tone=SILVER, lean=0.0, crook=0.01, bark=0.0, checks=4, flat=None, top="saw", x=0.0, staples=True, sides=22, lumps=0.08):
    """A wooden post whose face towards -z touches the wires' plane: the wires are stapled to it. An old post leans, along the fence or it
    would leave its wires, but it does not bend: over a post's length a crook of two centimetres already reads as a curved pole."""
    hs = np.array([-0.18, 0.1, 0.4, 0.75, 1.1, height])
    wob = crook * np.array([0, rng.normal(0, 0.3), rng.normal(0, 0.7), rng.normal(0, 1), rng.normal(0, 0.8), rng.normal(0, 0.6)])
    f = (hs + 0.18) / (height + 0.18)
    rr = r[0] + (r[1] - r[0]) * f
    pts = np.stack([x + np.tan(np.radians(lean)) * hs + wob, hs, WIRE_Z + rr * 1.02 + 0.004], 1)
    part = Mesh()
    log(part, pts, r[0], r[1], rng, sides=sides, step=0.022, checks=checks, knots=1.1, tone=tone, bark=bark, flat=flat, ends=("none", top), ground=0.0, lumps=lumps, check_depth=0.6, check_width=0.014)
    if staples:
        spots = []
        for y in STRANDS:
            xx = np.interp(y, hs, pts[:, 0])
            staple(part, rng, xx + rng.normal(0, 0.008), y, r[1])
            spots.append((xx, y, 0.0))
        stain(part, spots, reach=0.14, width=0.018)
    m.merge(part)


def t_post(m, rng, height=1.40, lean=0.0, tone="#4d5b45", rusty=0.4, tip=True, x=0.0):
    """A studded steel T-post, painted once: the wires clipped to its face."""
    part = Mesh()
    w, d, t = 0.035, 0.036, 0.0042
    # The flange towards the wires, the stem behind it.
    ring = np.array([(-w / 2, 0), (-w / 2, t), (-t / 2, t), (-t / 2, d), (t / 2, d), (t / 2, t), (w / 2, t), (w / 2, 0)])
    ys = np.linspace(-0.2, height, 60)
    bend = 0.004 * noise(np.stack([ys, 0 * ys], 1), 1.0, int(rng.integers(999)), 2)
    sec = np.stack([np.stack([ring[:, 0] + b, np.full(8, y), ring[:, 1] + 0.004], 1) for y, b in zip(ys, bend)])
    green, rust_ = lin(tone) / 0.78, np.array([0.21, 0.105, 0.060])
    f = noise(np.stack([np.repeat(ys, 8), np.tile(np.arange(8) * 0.02, 60), np.zeros(480)], 1), (5, 30, 1), int(rng.integers(999)), 3).reshape(60, 8)
    k = smooth(0.35 - rusty, 0.75 - rusty, f)[..., None]
    c = green * (1 - k) + rust_ * k
    if tip:
        white = (ys > height - 0.125)[:, None, None]
        c = np.where(white, c * 0.25 + 0.62 * (1 - 0.5 * k), c)
    dirt = (1 - smooth(0.0, 0.22, ys))[:, None, None]
    c = mix(c, np.array([0.20, 0.155, 0.11]), dirt[..., 0] * 0.6) if False else c * (1 - 0.6 * dirt) + np.array([0.20, 0.155, 0.11]) * 0.6 * dirt
    loft(part, "W_Rural_Paint", sec, np.clip(c, 0, 1), hard="all", flip=False, tag="tpost")
    for y in np.arange(0.10, height - 0.03, 0.054):
        i = int(np.argmin(np.abs(ys - y)))
        box(part, "W_Rural_Paint", (0.012, 0.010, 0.008), (bend[i], y, 0.0015), 0.002, np.clip(c[i, 0] * 0.9, 0, 1), tag="stud")
    for y in STRANDS:
        p = [(-0.024, y - 0.010, 0.012), (-0.019, y - 0.002, -0.002), (0.0, y + 0.0035, -0.0045), (0.019, y - 0.002, -0.002), (0.024, y - 0.010, 0.012)]
        tube(part, "W_Rural_Rust", curve(p, count=9), 0.0018, 5, (0.8, 0.75, 0.7), caps=False, tag="clip")
    m.merge(part.moved(matrix(rotation((0, 0, 1), -lean), (x, 0, 0))))


def dropper(m, rng, x, sags):
    """A twisted wire stay that keeps the four strands apart between posts."""
    ys = np.linspace(STRANDS[0] - 0.10, STRANDS[-1] + 0.07, 60)
    for k in (0, np.pi):
        a = ys * 60 + k
        tube(m, "W_Rural_Rust", np.stack([x + 0.0045 * np.cos(a) + 0.01 * np.sin(ys * 3), ys - np.interp(ys, STRANDS, sags) * 4 * (x / 3) * (1 - x / 3), 0.0045 * np.sin(a)], 1), 0.0019, 5, (0.6, 0.55, 0.52), tag="stay")


def tumbleweed(m, rng, at, size=0.36):
    """A dead Russian thistle: a ball of curved, forking twigs."""
    at = np.asarray(at, float)
    row = PALETTE["tumbleweed"]
    paths, widths = [], []
    root = at + (0.02, -size * 0.75, 0.05)
    for _ in range(46):
        d = unit(rng.normal(size=3) + (0, 0.55, 0))
        tip = at + d * size * rng.uniform(0.75, 1.05)
        mid = (root + tip) / 2 + unit(np.cross(d, rng.normal(size=3))) * size * rng.uniform(0.05, 0.35)
        main = curve([root, mid, tip], count=9)
        paths.append(main); widths.append(0.0042)
        for i in range(2, 9):
            for _ in range(3):
                e = unit(unit(main[i] - main[i - 1]) + rng.normal(0, 0.8, 3))
                n = rng.uniform(0.25, 0.6) * size * (1 - 0.06 * i)
                sub = curve([main[i], main[i] + e * n * 0.5 + rng.normal(0, 0.02, 3), main[i] + unit(e + rng.normal(0, 0.5, 3)) * n], count=9)
                r = np.linalg.norm(sub - at, axis=1)
                sub = at + (sub - at) * np.minimum(1, size * 1.06 / np.maximum(r, 1e-6))[:, None]
                paths.append(sub); widths.append(0.0024)
                if rng.random() < 0.8:
                    for j in (3, 5, 7):
                        g = unit(unit(sub[j] - sub[j - 1]) + rng.normal(0, 0.9, 3)) * rng.uniform(0.03, 0.09)
                        tw = sub[j] + g * np.linspace(0, 1, 9)[:, None] + rng.normal(0, 0.002, (9, 3)).cumsum(0) * 0.5
                        paths.append(tw); widths.append(0.0016)
    paths = np.array(paths)
    inner = np.clip(np.linalg.norm(paths - at, axis=2) / size, 0, 1)
    blades(m, paths, np.array(widths), row, rng, None, thin=0.12, fold=0.9, ao=0.35 + 0.65 * inner ** 1.5, tag="tumbleweed")


def caught_grass(m, rng, y, x0, x1, count, sags):
    """Dry grass the wind has hung on a wire."""
    x = rng.uniform(x0, x1, count)
    q = np.empty((count, 7, 3))
    f = np.linspace(0, 1, 7)
    for i in range(count):
        yy = y - sags * 4 * x[i] / 3 * (1 - x[i] / 3)
        length, a = rng.uniform(0.08, 0.26), rng.normal(0, 0.5)
        hang = rng.uniform(0.3, 0.7)
        u = (f - hang) * length
        q[i] = np.stack([x[i] + u * np.sin(a) + 0.01 * rng.normal(), yy + 0.004 - np.abs(u) * rng.uniform(0.6, 1.0) + rng.normal(0, 0.004), rng.normal(0, 0.006) + u * np.cos(a) * 0.7], 1)
    blades(m, q, rng.uniform(0.0018, 0.0035, count), PALETTE["grass_dry"], rng, None, thin=0.7, tag="caught")


def foot_grass(m, rng, x, z, count, spread=0.14, tall=0.30):
    """The tuft the mower and the cattle leave round a post."""
    a, d = rng.uniform(0, TAU, count), spread * np.sqrt(rng.random(count))
    h = tall * rng.uniform(0.35, 1.1, count)
    f = np.linspace(0, 1, 7)
    lean, bend = rng.uniform(0, TAU, count), rng.uniform(0.1, 0.7, count)
    q = np.empty((count, 7, 3))
    q[..., 0] = x + (d * np.cos(a))[:, None] + (np.cos(lean) * bend * h)[:, None] * f ** 2
    q[..., 2] = z + (d * np.sin(a))[:, None] + (np.sin(lean) * bend * h)[:, None] * f ** 2
    q[..., 1] = -0.02 + h[:, None] * (f - 0.18 * bend[:, None] * f ** 3)
    row = np.where(rng.random(count) < 0.45, PALETTE["grass_dry"], PALETTE["grass_green"])
    blades(m, q, rng.uniform(0.002, 0.0045, count), row, rng, tall * 1.1, thin=0.85, ao=0.45 + 0.55 * f[None] * np.ones((count, 1)), tag="tuft")


def wire_panel(name, seed, build):
    rng = np.random.default_rng(seed)
    m = Mesh(name)
    build(m, rng)
    m.bake_ao(cell=0.012, reach=0.30, strength=0.75, floor=0.35)
    write_glb(os.path.join(OUT, name + ".glb"), m)


def wire_1(m, rng):
    wood_post(m, rng, 1.46, (0.078, 0.060), SILVER, lean=2.5, checks=4)
    wires(m, rng, (0.02, 0.05, 0.03, 0.02)); foot_grass(m, rng, 0, 0.08, 90)


def wire_2(m, rng):
    t_post(m, rng, 1.38, lean=1.5, rusty=0.35)
    s = (0.03, 0.02, 0.09, 0.03)
    wires(m, rng, s); dropper(m, rng, 1.62, s); foot_grass(m, rng, 0, 0.02, 50, 0.10)


def wire_3(m, rng):
    wood_post(m, rng, 1.36, (0.085, 0.066), BROWN, lean=-9, bark=0.35, checks=3, lumps=0.14, top="chop")
    wires(m, rng, (0.06, 0.03, 0.02, 0.05)); caught_grass(m, rng, STRANDS[0], 0.3, 2.6, 60, 0.06); foot_grass(m, rng, -0.02, 0.09, 80)


def wire_4(m, rng):
    t_post(m, rng, 1.42, lean=-6, rusty=0.75, tip=False)
    s = (0.10, 0.04, 0.05, 0.12)
    wires(m, rng, s); tumbleweed(m, rng, (1.35, 0.40, 0.20), 0.36); caught_grass(m, rng, STRANDS[1], 0.5, 2.5, 25, 0.04); foot_grass(m, rng, 0, 0.02, 40, 0.10)


def wire_5(m, rng):
    # Split cedar: a wedge of a post.
    wood_post(m, rng, 1.50, (0.088, 0.070), PALE, lean=1.0, checks=5, flat=(2.2, 0.25), lumps=0.10)
    s = (0.02, 0.03, 0.02, 0.04)
    wires(m, rng, s); dropper(m, rng, 1.05, s); dropper(m, rng, 2.1, s); foot_grass(m, rng, 0, 0.08, 110, 0.16, 0.36)


def wire_6(m, rng):
    wood_post(m, rng, 1.40, (0.060, 0.045), TAN, lean=6, bark=0.15, checks=3, sides=18)
    wires(m, rng, (0.04, 0.12, 0.05, 0.03)); caught_grass(m, rng, STRANDS[0], 0.2, 2.8, 40, 0.04); foot_grass(m, rng, 0, 0.06, 70)


def wire_7(m, rng):
    # Pushed over along the line: what it gave way, the wires hang down.
    wood_post(m, rng, 1.33, (0.074, 0.058), DARK, lean=14, checks=6, crook=0.014, top="broken")
    wires(m, rng, (0.13, 0.33, 0.19, 0.42)); caught_grass(m, rng, STRANDS[1], 0.7, 2.4, 60, 0.33); foot_grass(m, rng, 0, 0.08, 130, 0.17, 0.38)


def wire_8(m, rng):
    # Rotted off at the ground, it hangs in the wires it once held; a stake driven beside it does its work.
    part = Mesh()
    wood_post(part, rng, 1.38, (0.080, 0.062), SILVER, lean=0.0, checks=5, bark=0.12, lumps=0.12)
    low = np.array([0, 0.92, 0.08])
    turn = rotation((0, 0, 1), 17.0) @ rotation((1, 0, 0), -5.0)
    for b in part.blocks:                          # what was in the ground stayed there
        b["p"][:, 1] = np.maximum(b["p"][:, 1], 0.02 + 0.03 * noise(b["p"][:, [0, 2]], 40.0, 88, 2))
    m.merge(part.moved(matrix(turn, low - turn @ low + np.array([0, 0.05, 0]))))
    t_post(m, rng, 1.30, lean=-4, rusty=0.85, tip=False, x=0.16)
    s = (0.17, 0.10, 0.24, 0.29)
    wires(m, rng, s); dropper(m, rng, 1.7, s); foot_grass(m, rng, 0, 0.08, 110, 0.16, 0.36)


def wire_broken(m, rng):
    wood_post(m, rng, 1.34, (0.074, 0.058), DARK, lean=17, checks=5, top="broken", staples=False)
    # The lowest two still hang from slot to slot; the third droops nearly to the ground; the top one has parted and curled back.
    wires(m, rng, (0.06, 0.22, 0.62, 0), skip=(3,))
    a = np.linspace(0, 1, 60)
    curl = np.stack([0.02 + 0.95 * a + 0.10 * np.sin(a * 17) * a, STRANDS[3] - 1.13 * np.minimum(1, a * 1.5) ** 1.5 + 0.09 * np.abs(np.sin(a * 13)) * a, 0.0 + 0.32 * a ** 1.5 + 0.12 * np.cos(a * 17) * a], 1)
    curl[:, 1] = np.maximum(curl[:, 1], 0.012)
    strand(m, rng, curl)
    b = np.linspace(0, 1, 50)
    back = np.stack([3.0 - 0.85 * b + 0.07 * np.sin(b * 15) * b, STRANDS[3] - 1.14 * np.minimum(1, b * 1.4) ** 1.4 + 0.05 * np.abs(np.sin(b * 11)) * b, -0.18 * b ** 1.4 + 0.08 * np.cos(b * 15) * b], 1)
    back[:, 1] = np.maximum(back[:, 1], 0.012)
    strand(m, rng, back)
    foot_grass(m, rng, 0.0, 0.08, 120, 0.18, 0.4)


def wire_end(m, rng):
    # The corner: a stout post, a second one 2.1 m on, a rail between them and the wire that braces them.
    wood_post(m, rng, 1.62, (0.105, 0.092), BROWN, lean=-1.0, checks=6, staples=False, sides=28)
    wood_post(m, rng, 1.50, (0.090, 0.078), SILVER, lean=2.0, checks=5, staples=False, sides=26, x=2.1)
    log(m, [(0.06, 1.20, 0.10), (1.05, 1.185, 0.095), (2.06, 1.21, 0.095)], 0.052, 0.045, rng, sides=20, checks=2, tone=SILVER)
    for k in (0, np.pi):
        s = np.linspace(0, 1, 170)
        p = np.stack([0.0 + 2.1 * s, 0.22 + 0.98 * s, 0.10 + 0 * s], 1)
        a = s * 95 + k
        p += np.stack([-0.42 * np.sin(a), 0.9 * np.sin(a), np.cos(a)], 1) * 0.006
        tube(m, "W_Rural_Rust", p, 0.0022, 5, (0.55, 0.48, 0.45), tag="brace")
    for x, y in ((0.0, 0.22), (2.1, 1.20)):
        a = np.linspace(0, TAU * 2.1, 40)
        tube(m, "W_Rural_Rust", np.stack([x + 0.112 * np.cos(a), y + 0.004 * a / TAU, 0.104 + 0.112 * np.sin(a)], 1), 0.0022, 5, (0.55, 0.48, 0.45), tag="brace")
    # The four strands end here: twice round the post and twisted back on themselves.
    for y in STRANDS:
        a = np.linspace(-np.pi / 2, TAU * 1.6, 40)
        tube(m, "W_Rural_Rust", np.stack([0.112 * np.cos(a), y + 0.005 * a / TAU, 0.108 + 0.112 * np.sin(a)], 1), 0.0024, 5, (0.6, 0.53, 0.5), tag="wrap")
    foot_grass(m, rng, 0, 0.1, 130, 0.2, 0.4); foot_grass(m, rng, 2.1, 0.1, 90, 0.17)


WIRES = {"fence_wire_1": (201, wire_1), "fence_wire_2": (202, wire_2), "fence_wire_3": (203, wire_3), "fence_wire_4": (204, wire_4), "fence_wire_5": (205, wire_5),
         "fence_wire_6": (206, wire_6), "fence_wire_broken": (207, wire_broken), "fence_wire_end": (208, wire_end), "fence_wire_7": (209, wire_7), "fence_wire_8": (210, wire_8)}


def palette():
    import json
    with open(os.path.join(ROOT, "textures", "plants_palette.json"), encoding="utf-8") as f:
        return {k: v["v"] for k, v in json.load(f)["rows"].items()}


PALETTE = palette()

if __name__ == "__main__":
    wanted = sys.argv[1:]
    print("fences")
    for name, (seed, spec) in BUCKS.items():
        if not wanted or name in wanted:
            buck_panel(name, seed, spec)
    for name, (seed, build) in WIRES.items():
        if not wanted or name in wanted:
            wire_panel(name, seed, build)
