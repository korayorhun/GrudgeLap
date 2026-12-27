"""The two fences of the ranch country: Import/World/Rural/fences/*.glb. Usage: python rural_fences.py [name ...]

Buck-and-rail (fence_buck_*) and post-and-wire (fence_wire_*); rural_bays.py has their list, their lengths and how they are dealt along a line. Every panel is made in the frame of the game's own bay
(game/src/FenceBuilder.cs, Instanced-8): x along the fence from 0 to the bay's length, y up, z across; its support stands at x = 0 and its rails or wires end at the length in the very places where the next
panel's begin, so that any variant follows any other. An _end piece closes a run: placed where the next panel would have stood.
strands.json, beside them, has the wires' own lines, which built.py draws where the modelled wire is thinner than a pixel."""
import json
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rural_bays
from rural_lib import ROOT, TAU, Mesh, blades, bolt, box, curve, grid_faces, lathe, lin, log, loft, matrix, mix, noise, plank, rotation, smooth, stones, tube, unit, write_glb

OUT = os.path.join(ROOT, "fences")
# Timber tones, multipliers of the scan (its mean albedo is 0.39): from the photographs of Mormon Row's corrals and the park's fences.
SILVER, PALE, TAN, BROWN, DARK = (0.60, 0.60, 0.60), (0.80, 0.79, 0.77), (0.72, 0.60, 0.45), (0.47, 0.42, 0.36), (0.34, 0.325, 0.31)
FRESH = (0.98, 0.76, 0.46)      # a pole peeled last summer: beside the old ones in Mormon Row's corrals it stands out like a new tooth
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


def slot(k, which, r, lift=0.0):
    """The rail's axis at a buck: (y, z). lift: nailed so much higher up the leg."""
    s = SLOTS[k]
    if s.get("kind") == "top":
        return np.array([s[which] + (r - 0.05) * 0.8 + lift, APART if which == "start" else -APART])
    h = s[which] + lift
    y, z = np.array([h, leg_z(h)]) + OUTWARD[1:] * (FACE + r if which == "start" else LAP + APART)
    return np.array([y, z if s["side"] < 0 else -z])


def hew(blocks, k, which, long=3.0):
    """Takes off what a rail's end has beyond the flat it shares with the rail it laps, and lets the cut run out along the rail."""
    side = SLOTS[k].get("side")
    n = np.array([0, 0, -1.0]) if side is None else np.array([0, OUTWARD[1], OUTWARD[2] * (1 if side < 0 else -1)])
    flat = 0.0 if side is None else LAP + n @ np.array([0, 0, leg_z(0.0) * (1 if side < 0 else -1)])
    out = 1.0 if which == "start" else -1.0           # the wood that goes: the inner rail's outer side, the outer rail's inner side
    for b in blocks:
        x = b["p"][:, 0]
        run = 0.35 * np.clip(x - 0.26 if which == "start" else long - 0.24 - x, 0, None)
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


def buck(m, rng, tones=(BROWN, BROWN), bark=(0.35, 0.2), lean=0.0, at=0.0, twist=0.0, tops=(0.0, 0.0), thick=(1.0, 1.0), turn=0.0):
    """Two crossed legs, side by side at the crossing and spiked together. tops: metres each is longer than most; twist: degrees it leans along the fence, turn: degrees it stands askew. The rails lie along the
    fence and slide on the legs' faces, so that neither takes them off it."""
    spots = []
    part = Mesh()
    for i, side in enumerate((-1, 1)):
        x = at + (0.045 if i == 0 else -0.045)
        r0, r1 = rng.uniform(0.060, 0.070) * thick[i], rng.uniform(0.044, 0.052) * thick[i]
        hs = np.array([-0.14, 0.15, 0.5, 0.95, 1.25, 1.42 + rng.uniform(-0.07, 0.07) + tops[i]])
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
    m.merge(part if not twist and not turn else part.moved(matrix(rotation((0, 1, 0), turn) @ rotation((0, 0, 1), twist))))


def rail(m, rng, k, tone, r=(0.055, 0.044), flat=None, bark=0.0, sag=0.01, over=(0.12, 0.12), bow=0.01, drop=None, ends=("saw", "saw"), nails=True, stop=None, long=3.0, low=None):
    """The rail of slot k from this panel's buck to the next, `long` metres on. drop, low: where its far, its near end has come down to, (y, z). stop: it ends broken there (x). over: how far it reaches past either
    buck: poles come in the lengths they grew in."""
    r0, r1 = r
    # Nobody measured: a rail begins and ends a hand's breadth higher or lower than its neighbours. No more than that, or a fence seen along its length is a plait (0.95).
    high = rng.normal(0, 0.008 if k == 0 else 0.021, 2).clip(-0.045, 0.045)
    a, b = slot(k, "start", r0, high[0]), slot(k, "end", r1, high[1])
    if drop is not None:
        b = np.asarray(drop, float)
    if low is not None:
        a = np.asarray(low, float)
    xs = np.array([-over[0], 0.0, 0.23 * long, 0.5 * long, 0.77 * long, long, long + over[1]])
    if stop:
        xs = np.array([-over[0], 0.0, stop * 0.3, stop * 0.6, stop * 0.85, stop])
    f = xs / long
    y = a[0] + (b[0] - a[0]) * f
    z = a[1] + (b[1] - a[1]) * f
    belly = np.clip(4 * f * (1 - f), -0.2, 1)
    y = y - sag * belly
    z = z + bow * belly * np.sign(z.mean() if abs(z.mean()) > 0.02 else rng.normal())
    pts = np.stack([xs, y + rng.normal(0, 0.004, len(xs)) * (belly > 0.1), z + rng.normal(0, 0.006, len(xs)) * (belly > 0.1)], 1)
    made = len(m.blocks)
    log(m, pts, r0, r1, rng, sides=18, step=0.032, checks=int(rng.integers(1, 3)), knots=1.0, tone=np.array(tone) * rng.uniform(0.93, 1.07), bark=bark, flat=flat, ends=ends, lumps=0.05, spiral=rng.normal(0, 0.25), ground=0.0 if drop is not None or low is not None else None)
    if low is None:
        hew(m.blocks[made:], k, "start", long)
    if drop is None and not stop:
        hew(m.blocks[made:], k, "end", long)
    if nails:
        spots = []
        for x, p, rr, there in ((0.045, a, r0, low is None), (long + 0.045, b, r1, drop is None and not stop)):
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
    long = rural_bays.LONG[name]
    m = Mesh(name)
    if spec.get("stands", True):
        buck(m, rng, spec.get("tones", (BROWN, DARK)), spec.get("bark", (0.4, 0.25)), spec.get("lean", 0.0), twist=spec.get("twist", 0), tops=spec.get("tops", (0.0, 0.0)), thick=spec.get("thick", (1.0, 1.0)), turn=spec.get("turn", 0.0))
    for k, r in enumerate(spec["rails"]):
        if r is None:
            continue
        r = dict(r)
        side = SLOTS[k].get("side", rng.choice([-1, 1]))
        if r.pop("split", False):
            r["flat"] = rail_flat(side, rng)
            r.setdefault("r", (0.066, 0.055))
        rail(m, rng, k, long=long, **r)
    spec.get("extra", lambda m, rng, long: None)(m, rng, long)
    m.bake_ao(cell=0.014, reach=0.35, strength=0.75, floor=0.35)
    write_glb(os.path.join(OUT, name + ".glb"), m)


def lying(m, rng, points, r0=0.045, r1=0.038, tone=RAIL, ends=("saw", "saw"), bark=0.0, sides=14):
    """A pole in the grass: points (x, y, z)."""
    log(m, points, r0, r1, rng, sides=sides, checks=1, tone=np.asarray(tone) * rng.uniform(0.85, 1.0), bark=bark, ends=ends, ground=0.0)


def lashed(m, rng, at, along, radius, turns=5, tone=(0.55, 0.48, 0.45)):
    """Fence wire wound round two poles that lie together, its end twisted: at, along: where and which way they run; radius: of both together, across and up."""
    at, t = np.asarray(at, float), unit(along)
    side = unit(np.cross(t, (0, 1, 0)))
    up = np.cross(side, t)
    a = np.linspace(0, TAU * turns, turns * 16)
    path = at + t * (0.055 * (a / a[-1] - 0.5) + 0.006 * np.sin(a * 0.37))[:, None] + side * (radius[0] * np.cos(a))[:, None] + up * (radius[1] * np.sin(a))[:, None]
    tail = path[-1] + np.array([(0.0, 0.0, 0.0), 0.02 * side + 0.02 * up, 0.045 * side - 0.01 * up + 0.02 * t, 0.06 * side - 0.05 * up])
    tube(m, "W_Rural_Rust", np.concatenate([path, tail[1:]]), 0.0021, 5, tone, caps=False, tag="lash")


def broken_extra(m, rng, long):
    # The other half of the top rail lies in the grass, a splintered end up.
    log(m, [(1.75, 0.10, 0.34), (2.3, 0.055, 0.46), (3.05, 0.045, 0.52), (3.4, 0.04, 0.50)], 0.050, 0.043, rng, sides=18, checks=2, tone=RAIL, ends=("broken", "saw"), ground=0.0)
    log(m, [(0.9, 0.04, -0.95), (1.4, 0.05, -0.90), (1.95, 0.04, -0.99)], 0.032, 0.026, rng, sides=12, checks=1, tone=RAIL, ends=("broken", "broken"), ground=0.0)


def end_extra(m, rng, long):
    # A prop against the last buck, and a flat stone it stands on.
    log(m, [(-0.02, 1.33, 0.09), (0.55, 0.72, 0.16), (1.25, -0.10, 0.22)], 0.046, 0.055, rng, sides=18, checks=2, tone=RAIL, bark=0.12, ground=0.0, ends=("saw", "saw"))


def spliced_extra(m, rng, long):
    # The top rail snapped: its two halves meet in the middle beside a shorter pole that somebody has wired to both.
    y0, z0 = slot(0, "start", 0.052)
    y1, z1 = slot(0, "end", 0.044)
    mid = 0.5 * (y0 + y1) - 0.075
    log(m, [(-0.34, y0 + 0.01, z0), (0.0, y0, z0), (0.8, y0 - 0.035, z0), (1.52, mid, 0.012)], 0.052, 0.045, rng, sides=18, checks=2, tone=np.array(RAIL) * 0.95, ends=("saw", "broken"))
    log(m, [(1.60, mid - 0.004, 0.006), (2.3, y1 - 0.030, z1), (long, y1, z1), (long + 0.22, y1 + 0.01, z1)], 0.046, 0.044, rng, sides=18, checks=2, tone=np.array(RAIL) * 1.02, ends=("broken", "saw"))
    log(m, [(0.86, mid + 0.050, 0.090), (1.55, mid + 0.012, 0.100), (2.34, mid + 0.055, 0.085)], 0.042, 0.036, rng, sides=16, checks=1, tone=np.array(TAN) * 1.08, bark=0.10)
    for x, dy in ((1.06, 0.034), (1.30, 0.016), (1.86, 0.012), (2.12, 0.030)):
        lashed(m, rng, (x, mid + dy, 0.050), (1, 0, 0), (0.105, 0.062), turns=int(rng.integers(3, 6)))


def wired_extra(m, rng, long):
    # Where the third rail was, two strands of old fence wire from buck to buck, and the rail's stub on its nail.
    for h, sag in ((0.80, 0.05), (0.66, 0.11)):
        y0, z0 = np.array([h, leg_z(h)]) + OUTWARD[1:] * (FACE + 0.004)
        xs = np.linspace(-0.03, long + 0.05, 9)
        f = xs / long
        strand(m, rng, np.stack([xs, y0 - sag * np.clip(4 * f * (1 - f), 0, 1), z0 - 0.012 * np.sin(np.pi * np.clip(f, 0, 1))], 1))
        for x in (0.045, long + 0.045):
            lashed(m, rng, (x, y0, z0 + 0.052), (0, 1, LEAN), (0.064, 0.064), turns=2)
    lying(m, rng, [(0.5, 0.035, -1.02), (1.6, 0.05, -0.93), (2.9, 0.04, -1.10)], 0.046, 0.037)


def three_extra(m, rng, long):
    # The rail that has come off lies where it fell, grown over.
    lying(m, rng, [(0.15, 0.10, -0.74), (1.2, 0.055, -0.92), (2.6, 0.03, -1.02), (3.3, 0.035, -1.05)], 0.048, 0.036)


def fallen_extra(m, rng, long):
    # A short pole leans where the top rail's end was.
    log(m, [(long - 0.62, -0.05, 0.62), (long - 0.35, 0.62, 0.34), (long - 0.10, 1.30, 0.05)], 0.036, 0.030, rng, sides=14, checks=1, tone=RAIL, ground=0.0, bark=0.1)


def propped_extra(m, rng, long):
    # The buck is on its way over: a pole holds it from the far side, its foot against a stone; a second one lies ready.
    log(m, [(0.02, 1.02, 0.12), (0.10, 0.55, 0.72), (0.18, -0.06, 1.46)], 0.044, 0.056, rng, sides=18, checks=2, tone=BROWN, bark=0.25, ground=0.0, ends=("saw", "saw"))
    stones(m, [(0.20, 0.05, 1.62), (0.33, 0.03, 1.50)], [0.27, 0.15], rng, [(0.50, 0.48, 0.45), (0.56, 0.53, 0.50)], rounded=False, soften=0.4, shapes=2)
    lying(m, rng, [(0.3, 0.04, 0.95), (1.5, 0.05, 1.05), (2.7, 0.03, 0.92)], 0.040, 0.030, tone=DARK, bark=0.3)


def doubled_extra(m, rng, long):
    # A second pole laid on the top one, for the elk that kept jumping it.
    y, z = slot(0, "start", 0.050)
    log(m, [(-0.40, y + 0.088, 0.035), (1.0, y + 0.078, 0.022), (2.2, y + 0.086, -0.028), (long + 0.30, y + 0.094, -0.040)], 0.040, 0.030, rng, sides=16, checks=1, tone=np.array(RAIL) * 1.05, bark=0.06, ends=("saw", "saw"))


def tree_extra(m, rng, long):
    """A lodgepole that died standing has come down across the fence: no bark, no twigs, the stubs of its branches. It has taken the top rail with it and lies on the second."""
    a, b = np.array([1.05, 0.02, -3.9]), np.array([2.05, 1.42, 3.55])
    path = np.array([a, a + (b - a) * 0.30 + (0, 0.10, 0), a + (b - a) * 0.55 + (0, 0.045, 0), a + (b - a) * 0.78, b + (0, -0.24, 0)])
    log(m, path, 0.088, 0.034, rng, sides=20, step=0.045, checks=4, knots=1.6, tone=np.array(SILVER) * 1.12, bark=0.08, ends=("broken", "broken"), ground=0.0, spiral=0.5, check_depth=0.35)
    q = curve(path, count=60)
    t = unit(np.gradient(q, axis=0))
    for i in range(6, 59):
        if rng.random() < 0.62:
            out = unit(np.cross(t[i], unit(rng.normal(size=3))) + 0.35 * t[i])
            size = rng.uniform(0.08, 0.42) * (0.55 + 0.45 * i / 59)
            if q[i][1] + out[1] * size < 0.01:
                continue
            tube(m, "W_Rural_Wood", curve([q[i], q[i] + out * size * 0.6, q[i] + out * size + (0, -0.12 * size, 0)], count=5), np.linspace(0.011, 0.004, 5), 6, np.array(SILVER) * rng.uniform(0.85, 1.15), tag="stub")
    lying(m, rng, [(0.55, 0.03, 0.62), (1.1, 0.05, 0.70), (1.75, 0.035, 0.66)], 0.046, 0.042, ends=("broken", "broken"))
    lying(m, rng, [(1.9, 0.18, 0.42), (2.5, 0.09, 0.56), (long + 0.4, 0.035, 0.66)], 0.046, 0.042, ends=("broken", "saw"))


def down_extra(m, rng, long):
    """The buck that has rotted off and fallen over: both legs lie across each other in the grass, what was in the ground stayed there."""
    log(m, [(-0.42, 0.055, -0.86), (0.05, 0.075, -0.10), (0.30, 0.10, 0.58), (0.36, 0.10, 0.80)], 0.066, 0.050, rng, sides=20, checks=3, tone=DARK, bark=0.35, ends=("broken", "saw"), ground=0.0, lumps=0.09)
    log(m, [(0.52, 0.05, -0.76), (0.12, 0.155, -0.08), (-0.20, 0.20, 0.55), (-0.27, 0.185, 0.76)], 0.063, 0.047, rng, sides=20, checks=2, tone=BROWN, bark=0.5, ends=("broken", "chop"), ground=0.0, lumps=0.09)


def gap_extra(m, rng, long):
    # The poles lie as they were dragged aside, one across the other; one end has been driven over.
    lying(m, rng, [(0.7, 0.045, -0.30), (1.9, 0.05, -0.92), (3.2, 0.04, -1.62)], 0.050, 0.040, ends=("broken", "saw"))
    lying(m, rng, [(0.9, 0.05, 0.42), (1.7, 0.115, -0.52), (2.4, 0.06, -1.55)], 0.048, 0.037, ends=("broken", "saw"))
    lying(m, rng, [(1.5, 0.04, 0.95), (2.6, 0.045, 1.12), (4.0, 0.035, 0.98)], 0.046, 0.036)
    lying(m, rng, [(0.62, 0.03, 0.26), (0.95, 0.035, 0.36)], 0.040, 0.036, ends=("broken", "broken"))


def rails(*more):
    """The four rails of a sound bay, each with what is its own."""
    return [{"tone": RAIL, **r} for r in more] + [None]


BUCKS = {
    # Four rails in every sound bay, none in the last slot: what one bay has and the next lacks is a dash in a line again, and a fifth rail on the far side would close what one sees the grass through.
    # What tells the bays apart is what a passer-by sees of a real one: how far the poles reach past the bucks, how long the bucks' own legs were left, how they lean, how much a pole hangs or bows.
    "fence_buck_1": (101, dict(tones=(BROWN, DARK), tops=(0.05, -0.04), rails=rails(dict(r=(0.058, 0.045), over=(0.16, 0.42)), dict(split=True, sag=0.012, over=(0.12, 0.30)), dict(bark=0.05, over=(0.34, 0.14)), dict(sag=-0.006)))),
    "fence_buck_2": (102, dict(tones=(DARK, BROWN), lean=0.05, twist=-4, tops=(0.22, 0.02), rails=rails(dict(bark=0.07, sag=0.022, over=(0.48, 0.14)), dict(tone=TAN, r=(0.052, 0.040)), dict(split=True, over=(0.14, 0.55)), dict(sag=0.020, bow=0.016)))),
    "fence_buck_3": (103, dict(tones=(BROWN, BROWN), bark=(0.6, 0.5), tops=(-0.08, 0.16), rails=rails(dict(bark=0.06, sag=0.008, over=(0.12, 0.24)), dict(sag=0.010, over=(0.40, 0.12)), dict(r=(0.060, 0.048), sag=0.030, bow=0.004), dict(over=(0.16, 0.36))))),
    "fence_buck_4": (104, dict(tones=(DARK, DARK), lean=-0.06, twist=6, tops=(0.10, 0.28), rails=rails(dict(split=True, sag=0.018, over=(0.22, 0.14)), dict(bark=0.08, over=(0.14, 0.48)), dict(sag=0.024, bow=0.030), dict(split=True, sag=-0.008, over=(0.30, 0.14))))),
    "fence_buck_5": (105, dict(tones=(BROWN, DARK), bark=(0.3, 0.1), tops=(-0.10, -0.06), thick=(0.85, 0.9), rails=rails(dict(r=(0.050, 0.038), sag=0.034, bow=0.022, over=(0.14, 0.62)), dict(sag=0.006), dict(bark=0.05, sag=-0.010, over=(0.26, 0.12)), dict(split=True, sag=0.010)))),
    "fence_buck_6": (106, dict(tones=(DARK, BROWN), bark=(0.1, 0.5), lean=0.03, tops=(0.02, 0.10), rails=rails(dict(r=(0.062, 0.050), sag=0.006, over=(0.30, 0.20)), dict(r=(0.050, 0.038), sag=0.024, over=(0.12, 0.40)), dict(sag=0.012), dict(split=True, sag=0.013, over=(0.44, 0.12))))),
    "fence_buck_7": (111, dict(tones=(SILVER, BROWN), bark=(0.0, 0.2), twist=9, tops=(0.30, 0.05), rails=rails(dict(r=(0.054, 0.042), sag=0.030, over=(0.12, 0.26)), dict(sag=0.018, bow=0.045, over=(0.36, 0.14)), dict(split=True, over=(0.12, 0.22)), dict(bark=0.10, sag=0.004)))),
    "fence_buck_8": (112, dict(tones=(DARK, DARK), bark=(0.7, 0.6), twist=-7, thick=(1.15, 1.05), tops=(0.0, 0.18), rails=rails(dict(r=(0.066, 0.050), sag=0.004, over=(0.24, 0.14)), dict(r=(0.058, 0.046), over=(0.14, 0.34)), dict(sag=0.034, r=(0.048, 0.036)), dict(sag=0.008, over=(0.52, 0.12))))),
    "fence_buck_9": (113, dict(tones=(BROWN, SILVER), bark=(0.2, 0.0), lean=0.08, tops=(-0.12, 0.34), rails=rails(dict(sag=-0.012, over=(0.14, 0.12)), dict(split=True, sag=0.016, over=(0.22, 0.12)), dict(bark=0.12, over=(0.12, 0.66)), dict(sag=0.022, bow=0.028)))),
    "fence_buck_10": (114, dict(tones=(DARK, BROWN), twist=3, turn=8, tops=(0.14, 0.12), rails=rails(dict(split=True, sag=0.026, over=(0.56, 0.16)), dict(sag=0.012, over=(0.12, 0.20)), dict(sag=0.010, bow=-0.020), dict(r=(0.050, 0.038), sag=0.030, over=(0.20, 0.30))))),
    "fence_buck_11": (115, dict(tones=(BROWN, BROWN), bark=(0.05, 0.05), twist=-10, tops=(0.06, -0.10), rails=rails(dict(bark=0.05, sag=0.044, r=(0.054, 0.040), over=(0.18, 0.34)), dict(sag=0.004, over=(0.50, 0.12)), dict(split=True, sag=0.020), dict(over=(0.14, 0.14), sag=0.014)))),
    "fence_buck_12": (116, dict(tones=(DARK, SILVER), bark=(0.45, 0.0), thick=(0.9, 1.15), tops=(0.38, -0.05), turn=-7, rails=rails(dict(r=(0.060, 0.050), sag=0.010, over=(0.12, 0.12)), dict(tone=TAN, r=(0.054, 0.044), over=(0.16, 0.44)), dict(sag=0.028, over=(0.30, 0.12)), dict(split=True, sag=0.006)))),
    "fence_buck_13": (117, dict(tones=(BROWN, DARK), bark=(0.5, 0.3), twist=5, tops=(-0.04, 0.08), rails=rails(dict(r=(0.056, 0.042), sag=0.016, bow=0.040, over=(0.34, 0.50)), dict(sag=0.020, over=(0.12, 0.12)), dict(sag=-0.006, over=(0.12, 0.28)), dict(bark=0.08, sag=0.026, over=(0.24, 0.16))))),
    "fence_buck_14": (118, dict(tones=(BROWN, BROWN), bark=(0.15, 0.4), lean=-0.04, tops=(0.18, 0.20), thick=(1.05, 0.85), rails=rails(dict(split=True, sag=0.008, over=(0.14, 0.18)), dict(r=(0.060, 0.048), sag=0.030, over=(0.12, 0.38)), dict(over=(0.46, 0.14)), dict(sag=0.010, r=(0.046, 0.036))))),
    "fence_buck_15": (119, dict(tones=(DARK, BROWN), bark=(0.3, 0.6), twist=-3, tops=(-0.06, 0.24), rails=rails(dict(r=(0.050, 0.040), sag=0.038, over=(0.12, 0.30)), dict(split=True, sag=0.010, over=(0.32, 0.12)), dict(sag=0.016, bow=0.050, over=(0.14, 0.16)), dict(over=(0.12, 0.58), sag=0.004)))),
    "fence_buck_16": (120, dict(tones=(SILVER, DARK), bark=(0.0, 0.35), twist=7, tops=(0.10, -0.12), turn=5, rails=rails(dict(bark=0.04, sag=0.018, over=(0.26, 0.12)), dict(sag=0.026, over=(0.14, 0.26)), dict(split=True, sag=0.022, over=(0.12, 0.46)), dict(sag=-0.004, over=(0.38, 0.14))))),
    # Seen once in a long while: what somebody has mended, and what nobody has yet. They hold as the others do.
    "fence_buck_spliced": (131, dict(tones=(BROWN, DARK), tops=(0.12, 0.0), rails=[None, dict(tone=RAIL, sag=0.012, over=(0.2, 0.3)), dict(tone=RAIL, bark=0.06), dict(tone=RAIL, split=True, sag=0.02), None], extra=spliced_extra)),
    "fence_buck_wired": (132, dict(tones=(DARK, BROWN), twist=-6, tops=(0.0, 0.2), rails=[dict(tone=RAIL, sag=0.02, over=(0.3, 0.14)), dict(tone=RAIL, sag=0.01), None, None, None], extra=wired_extra)),
    "fence_buck_three": (133, dict(tones=(BROWN, BROWN), twist=4, rails=[dict(tone=RAIL, sag=0.05, r=(0.052, 0.040), over=(0.14, 0.4)), None, dict(tone=RAIL, split=True, sag=0.03), dict(tone=RAIL, sag=0.02, over=(0.4, 0.14)), None], extra=three_extra)),
    "fence_buck_fallen": (134, dict(tones=(DARK, DARK), bark=(0.5, 0.3), tops=(0.2, 0.05), rails=[dict(tone=RAIL, drop=(0.30, -0.80), over=(0.14, 0.45), sag=-0.01, bow=0), dict(tone=RAIL, sag=0.02), dict(tone=RAIL, over=(0.3, 0.12)), dict(tone=RAIL, split=True, sag=0.015), None], extra=fallen_extra)),
    "fence_buck_propped": (135, dict(tones=(BROWN, DARK), twist=13, lean=0.05, tops=(0.05, 0.25), rails=[dict(tone=RAIL, sag=0.03, over=(0.12, 0.3)), dict(tone=RAIL, split=True, sag=0.01), dict(tone=RAIL, sag=0.02, over=(0.34, 0.12)), dict(tone=RAIL, sag=0.01), None], extra=propped_extra)),
    "fence_buck_new": (136, dict(tones=(FRESH, DARK), bark=(0.12, 0.4), tops=(0.24, 0.0), rails=[dict(tone=FRESH, bark=0.10, sag=0.01, r=(0.058, 0.046), over=(0.36, 0.5)), dict(tone=RAIL, sag=0.02), dict(tone=np.array(FRESH) * 0.92, r=(0.054, 0.042), sag=0.006, bark=0.05, over=(0.12, 0.34)), dict(tone=RAIL, split=True, sag=0.02), None])),
    "fence_buck_doubled": (137, dict(tones=(DARK, BROWN), bark=(0.2, 0.2), tops=(0.16, 0.16), rails=[dict(tone=RAIL, sag=0.008, over=(0.2, 0.2)), dict(tone=RAIL, sag=0.02), dict(tone=RAIL, over=(0.12, 0.4)), dict(tone=RAIL, sag=0.01), dict(tone=RAIL, r=(0.046, 0.036), sag=0.02, over=(0.3, 0.2))], extra=doubled_extra)),
    "fence_buck_crooked": (138, dict(tones=(BROWN, SILVER), twist=-12, turn=-9, tops=(0.32, -0.05), rails=[dict(tone=RAIL, sag=-0.07, bow=0.10, r=(0.060, 0.040), over=(0.14, 0.34)), dict(tone=RAIL, sag=0.045, bow=0.02), dict(tone=RAIL, sag=-0.03, bow=0.12, over=(0.12, 0.26)), dict(tone=RAIL, split=True, sag=0.03), None])),
    "fence_buck_tree": (139, dict(tones=(DARK, BROWN), twist=6, rails=[None, dict(tone=RAIL, sag=0.05), dict(tone=RAIL, sag=0.09, r=(0.06, 0.05)), dict(tone=RAIL, sag=0.14, split=True), None], extra=tree_extra)),
    # Down: nobody is held there (GlpRoadside.cpp gets no tag for a bay whose name says broken).
    "fence_buck_broken": (107, dict(tones=(DARK, BROWN), lean=0.10, twist=-5, rails=[dict(tone=RAIL, stop=1.62, drop=(0.50, 0.24), sag=0.02, ends=("saw", "broken")), dict(tone=RAIL, sag=0.03), dict(tone=RAIL, bark=0.08, drop=(0.05, -0.66), over=(0.12, 0.05), sag=-0.02, bow=0),
                                                                                       dict(tone=RAIL, split=True, drop=(0.40, -0.44), over=(0.12, 0.16), sag=0.02), None], extra=broken_extra)),
    # These two follow each other: the rails go down to a buck that lies on the ground, and up again to the next that stands.
    "fence_buck_broken_2": (141, dict(tones=(BROWN, DARK), twist=8, tops=(0.1, 0.1), rails=[dict(tone=RAIL, drop=(0.31, 0.10), over=(0.3, 0.25), sag=0.02, bow=0), dict(tone=RAIL, drop=(0.05, -0.80), over=(0.12, 0.4), sag=-0.02, bow=0), dict(tone=RAIL, drop=(0.10, -0.52), over=(0.14, 0.12), sag=0.0, bow=0),
                                                                                             dict(tone=RAIL, split=True, drop=(0.24, -0.26), over=(0.2, 0.5), sag=0.03, bow=0), None])),
    "fence_buck_broken_3": (142, dict(stands=False, rails=[dict(tone=RAIL, low=(0.27, 0.22), over=(0.35, 0.3), sag=0.03, bow=0), dict(tone=RAIL, low=(0.04, -0.94), over=(0.1, 0.14), sag=-0.01, bow=0), dict(tone=RAIL, low=(0.07, -0.66), over=(0.45, 0.12), sag=0.0, bow=0),
                                                                    dict(tone=RAIL, split=True, low=(0.20, -0.38), over=(0.2, 0.2), sag=0.02, bow=0), None], extra=down_extra)),
    "fence_buck_broken_4": (143, dict(tones=(DARK, BROWN), twist=-9, tops=(0.0, 0.3), rails=[dict(tone=RAIL, stop=0.52, drop=(0.85, 0.05), sag=0.0, ends=("saw", "broken")), None, dict(tone=RAIL, stop=0.80, drop=(0.10, -0.62), sag=0.0, ends=("saw", "broken")), None, None], extra=gap_extra)),
    "fence_buck_end": (108, dict(tones=(BROWN, BROWN), bark=(0.3, 0.4), rails=[None] * 5, extra=end_extra)),
}

# ---- posts and barbed wire -----------------------------------------------------------------------------------------------------

STRANDS = (0.41, 0.66, 0.92, 1.17)      # heights of the wires, which run in the plane z = 0
WIRE_Z = 0.0
RUNS = []                               # the strands of the panel in hand, each as a line of few points


def simple(q, off=0.004):
    """The points of a path that are needed for its chords to stay within `off` metres of it (Douglas and Peucker)."""
    a, b = q[0], q[-1]
    along = b - a
    t = np.clip((q - a) @ along / max(along @ along, 1e-12), 0, 1)
    away = np.linalg.norm(q - a - t[:, None] * along, axis=1)
    k = int(np.argmax(away))
    if away[k] <= off or len(q) < 3:
        return [a, b]
    return simple(q[: k + 1], off)[:-1] + simple(q[k:], off)


def strand(m, rng, path, tone=(0.62, 0.55, 0.52), barbs=True, radius=0.0017, pitch=0.075, step=0.0125, every=0.125, slot="W_Rural_Barb"):
    """Barbed wire along a path: two wires twisted round each other, a four-pointed barb every five inches. In a slot of its own: it ends where it gets thinner than a pixel and falls into
    dashes, and its line goes on alone (built.py, fence_lines)."""
    q = curve(path, step=step)
    RUNS.append(np.round(simple(q), 4).tolist())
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
        tube(m, slot, p, radius, 5, c, caps=False, tag="wire")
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
        tube(m, slot, wrap, 0.0012, 4, c[i], caps=False, tag="barb")
        for j in range(4):
            d = spin + j * TAU / 4 + rng.uniform(-0.35, 0.35)
            n = u * np.cos(d) + v * np.sin(d)
            root = o + n * radius * 1.5 + ax * (0.004 if j % 2 else -0.004)
            tube(m, slot, [root, root + n * 0.0075 + ax * rng.normal(0, 0.002), root + n * 0.0135 + ax * rng.normal(0, 0.004)], [0.0012, 0.0011, 0.0004], 4, c[i], caps=False, tag="barb")


def wires(m, rng, sags, long, tones=None, skip=()):
    """The four strands from the slots at x = 0 to those at the bay's length, sagging by `sags` (m), a little uneven."""
    for k, y in enumerate(STRANDS):
        if k in skip:
            continue
        xs = np.linspace(0, long, 9)
        f = xs / long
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


def dropper(m, rng, x, sags, long):
    """A twisted wire stay that keeps the four strands apart between posts."""
    ys = np.linspace(STRANDS[0] - 0.10, STRANDS[-1] + 0.07, 60)
    for k in (0, np.pi):
        a = ys * 60 + k
        tube(m, "W_Rural_Rust", np.stack([x + 0.0045 * np.cos(a) + 0.01 * np.sin(ys * 3), ys - np.interp(ys, STRANDS, sags) * 4 * (x / long) * (1 - x / long), 0.0045 * np.sin(a)], 1), 0.0019, 5, (0.6, 0.55, 0.52), tag="stay")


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


def caught_grass(m, rng, y, x0, x1, count, sags, long):
    """Dry grass the wind has hung on a wire."""
    x = rng.uniform(x0, x1, count)
    q = np.empty((count, 7, 3))
    f = np.linspace(0, 1, 7)
    for i in range(count):
        yy = y - sags * 4 * x[i] / long * (1 - x[i] / long)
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
    build(m, rng, rural_bays.LONG[name])
    m.bake_ao(cell=0.012, reach=0.30, strength=0.75, floor=0.35)
    write_glb(os.path.join(OUT, name + ".glb"), m)


def wire_1(m, rng, long):
    wood_post(m, rng, 1.46, (0.078, 0.060), SILVER, lean=2.5, checks=4)
    wires(m, rng, (0.02, 0.05, 0.03, 0.02), long); foot_grass(m, rng, 0, 0.08, 90)


def wire_2(m, rng, long):
    t_post(m, rng, 1.38, lean=1.5, rusty=0.35)
    s = (0.03, 0.02, 0.09, 0.03)
    wires(m, rng, s, long); dropper(m, rng, 1.62, s, long); foot_grass(m, rng, 0, 0.02, 50, 0.10)


def wire_3(m, rng, long):
    wood_post(m, rng, 1.36, (0.085, 0.066), BROWN, lean=-9, bark=0.35, checks=3, lumps=0.14, top="chop")
    wires(m, rng, (0.06, 0.03, 0.02, 0.05), long); caught_grass(m, rng, STRANDS[0], 0.3, 2.6, 60, 0.06, long); foot_grass(m, rng, -0.02, 0.09, 80)


def wire_4(m, rng, long):
    t_post(m, rng, 1.42, lean=-6, rusty=0.75, tip=False)
    s = (0.10, 0.04, 0.05, 0.12)
    wires(m, rng, s, long); tumbleweed(m, rng, (1.35, 0.40, 0.20), 0.36); caught_grass(m, rng, STRANDS[1], 0.5, 2.5, 25, 0.04, long); foot_grass(m, rng, 0, 0.02, 40, 0.10)


def wire_5(m, rng, long):
    # Split cedar: a wedge of a post.
    wood_post(m, rng, 1.50, (0.088, 0.070), PALE, lean=1.0, checks=5, flat=(2.2, 0.25), lumps=0.10)
    s = (0.02, 0.03, 0.02, 0.04)
    wires(m, rng, s, long); dropper(m, rng, 1.05, s, long); dropper(m, rng, 2.1, s, long); foot_grass(m, rng, 0, 0.08, 110, 0.16, 0.36)


def wire_6(m, rng, long):
    wood_post(m, rng, 1.40, (0.060, 0.045), TAN, lean=6, bark=0.15, checks=3, sides=18)
    wires(m, rng, (0.04, 0.12, 0.05, 0.03), long); caught_grass(m, rng, STRANDS[0], 0.2, 2.8, 40, 0.04, long); foot_grass(m, rng, 0, 0.06, 70)


def wire_7(m, rng, long):
    # Pushed over along the line: what it gave way, the wires hang down.
    wood_post(m, rng, 1.33, (0.074, 0.058), DARK, lean=14, checks=6, crook=0.014, top="broken")
    wires(m, rng, (0.13, 0.33, 0.19, 0.42), long); caught_grass(m, rng, STRANDS[1], 0.7, 2.4, 60, 0.33, long); foot_grass(m, rng, 0, 0.08, 130, 0.17, 0.38)


def wire_8(m, rng, long):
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
    wires(m, rng, s, long); dropper(m, rng, 1.7, s, long); foot_grass(m, rng, 0, 0.08, 110, 0.16, 0.36)


def wire_9(m, rng, long):
    # A railway sleeper, sawn square, black with old creosote; the line has lent more than one to its neighbours.
    plank(m, (0.0, -0.18, 0.112), (0.012, 1.44, 0.116), 0.205, 0.165, rng, up=(0, 0, 1), tone=(0.30, 0.275, 0.25), step=0.05, warp=0.003, worn=0.012, ragged=0.010, checks=3, splits=4, split=(0.007, 0.035), rough=0.0025, tag="tie")
    for y in STRANDS:
        staple(m, rng, 0.006 * y + rng.normal(0, 0.03), y, 0.05)
    s = (0.02, 0.02, 0.03, 0.02)
    wires(m, rng, s, long); dropper(m, rng, 1.7, s, long); foot_grass(m, rng, 0, 0.11, 130, 0.20, 0.34)


def wire_10(m, rng, long):
    # Juniper, as it was cut: crooked, its bark in strips, a fork left where the wire could lie.
    wood_post(m, rng, 1.30, (0.066, 0.050), BROWN, lean=5, bark=0.55, checks=2, crook=0.035, lumps=0.20, top="chop", sides=18)
    log(m, [(0.125, 1.06, 0.060), (0.19, 1.28, 0.045), (0.215, 1.52, 0.020)], 0.034, 0.024, rng, sides=12, checks=1, tone=BROWN, bark=0.4, ends=("none", "chop"))
    wires(m, rng, (0.05, 0.04, 0.08, 0.03), long); caught_grass(m, rng, STRANDS[0], 0.2, 1.4, 34, 0.05, long); foot_grass(m, rng, 0, 0.07, 95, 0.15, 0.40)


def wire_11(m, rng, long):
    # The old post rotted at its foot; a thinner one stands beside it, wired to it twice.
    wood_post(m, rng, 1.22, (0.080, 0.066), DARK, lean=-7, checks=6, top="broken", bark=0.1, lumps=0.12)
    log(m, [(0.135, -0.15, 0.10), (0.12, 0.6, 0.085), (0.095, 1.52, 0.078)], 0.046, 0.038, rng, sides=16, checks=2, tone=TAN, bark=0.2, ground=0.0)
    for y, x in ((0.52, 0.030), (0.98, -0.004)):
        lashed(m, rng, (x, y, 0.082), (0, 1, 0), (0.158, 0.088), turns=4)
    s = (0.06, 0.05, 0.03, 0.10)
    wires(m, rng, s, long); foot_grass(m, rng, 0.05, 0.08, 120, 0.18, 0.36)


def wire_12(m, rng, long):
    # Steel, straight and nearly new: the paint is still on it.
    t_post(m, rng, 1.44, lean=-1.0, rusty=0.08)
    s = (0.02, 0.02, 0.03, 0.02)
    wires(m, rng, s, long); dropper(m, rng, 1.15, s, long); dropper(m, rng, 2.35, s, long); foot_grass(m, rng, 0, 0.02, 44, 0.09, 0.26)


def wire_13(m, rng, long):
    # Set last year: yellow as a new tooth, its bark half off, the wires drawn tight to it.
    wood_post(m, rng, 1.52, (0.074, 0.064), FRESH, lean=-0.5, checks=1, bark=0.10, sides=24)
    wires(m, rng, (0.01, 0.015, 0.01, 0.01), long, tones=[(0.72, 0.68, 0.66)] * 4); foot_grass(m, rng, 0, 0.08, 40, 0.13, 0.2)


def wire_14(m, rng, long):
    # Bent by the snow that slid off the road's bank: a steel post does not break.
    part = Mesh()
    t_post(part, rng, 1.40, lean=0.0, rusty=0.65, tip=True)
    for b in part.blocks:
        y = b["p"][:, 1]
        a = np.radians(31.0) * smooth(0.30, 0.62, y)
        over = np.clip(y - 0.46, 0, None)
        b["p"] = np.stack([b["p"][:, 0] - np.sin(a) * over, np.minimum(y, 0.46) + np.cos(a) * over, b["p"][:, 2]], 1)
    m.merge(part)
    s = (0.05, 0.16, 0.24, 0.30)
    wires(m, rng, s, long); dropper(m, rng, 1.5, s, long); foot_grass(m, rng, 0, 0.02, 60, 0.12, 0.36)


def wire_15(m, rng, long):
    # Broken off above the third wire: the fourth runs on without it.
    wood_post(m, rng, 1.02, (0.082, 0.070), SILVER, lean=3, checks=6, top="broken", lumps=0.10, bark=0.06)
    wires(m, rng, (0.03, 0.05, 0.04, 0.22), long); caught_grass(m, rng, STRANDS[1], 0.3, 2.3, 40, 0.05, long); foot_grass(m, rng, 0, 0.08, 140, 0.18, 0.44)


def wire_16(m, rng, long):
    # A split stake nobody straightened, a strand off its staple and down in the grass.
    wood_post(m, rng, 1.40, (0.064, 0.046), PALE, lean=-13, checks=4, flat=(0.9, 0.35), lumps=0.12, sides=18)
    wires(m, rng, (0.04, 0.0, 0.06, 0.05), long, skip=(1,))
    xs = np.array([0.0, 0.25, 0.7, 1.3, 1.9, 2.5, long - 0.2, long])
    ys = np.array([STRANDS[1], 0.45, 0.10, 0.03, 0.035, 0.12, 0.46, STRANDS[1]])
    strand(m, rng, np.stack([xs, ys, np.array([0, 0.03, 0.09, 0.14, 0.11, 0.05, 0.01, 0])], 1))
    foot_grass(m, rng, 0, 0.07, 80, 0.14, 0.32)


def wire_17(m, rng, long):
    """What was left over when this stretch was strung hangs on its post: a coil of old wire, and a spare staple can."""
    wood_post(m, rng, 1.44, (0.084, 0.068), BROWN, lean=1.5, checks=5, bark=0.2)
    n = 26 * 40
    a = np.linspace(0, TAU * 26, n)
    seed = int(rng.integers(999))
    r = 0.235 + 0.026 * noise(np.stack([a * 0.31, 0 * a], 1), 1.0, seed, 2) + 0.012 * np.sin(a * 1.618)
    # It hangs over the post's head, flat against its far side, lower than the top by its own radius, a little drawn out by its weight.
    q = np.stack([r * np.sin(a), 1.265 + 1.14 * r * np.cos(a), 0.155 + 0.030 * noise(np.stack([a * 0.23, 0 * a + 7], 1), 1.0, seed + 1, 2) + 0.020 * np.sin(a / 26)], 1)
    lean_ = np.clip((q[:, 1] - 1.02) / 0.5, 0, 1)
    q[:, 2] -= 0.075 * lean_
    tube(m, "W_Rural_Rust", q, 0.0021, 5, (0.62, 0.52, 0.47), caps=False, tag="coil")
    for d in (0.6, 2.3, 4.1):
        lashed(m, rng, (0.235 * np.sin(d), 1.265 + 0.268 * np.cos(d), 0.150 - 0.075 * np.clip((0.245 + 0.268 * np.cos(d)) / 0.5, 0, 1)), (np.cos(d), -np.sin(d), 0), (0.030, 0.030), turns=3)
    wires(m, rng, (0.03, 0.04, 0.03, 0.03), long); foot_grass(m, rng, 0, 0.08, 120, 0.18, 0.36)


def wire_18(m, rng, long):
    # The wind's side: a thistle and last year's grass have piled up against it.
    wood_post(m, rng, 1.38, (0.076, 0.060), SILVER, lean=8, checks=5, bark=0.08)
    s = (0.11, 0.07, 0.05, 0.04)
    wires(m, rng, s, long)
    tumbleweed(m, rng, (0.62, 0.34, 0.16), 0.34)
    for k in (0, 1):
        caught_grass(m, rng, STRANDS[k], 0.2, 2.8, 90, s[k], long)
    foot_grass(m, rng, 0, 0.08, 150, 0.22, 0.42)


def wire_19(m, rng, long):
    # Thin and tall, leaning the other way than its neighbours; a rag of baler twine on the top wire.
    wood_post(m, rng, 1.62, (0.056, 0.043), TAN, lean=-8, checks=2, bark=0.25, crook=0.02, sides=16, top="chop")
    wires(m, rng, (0.05, 0.03, 0.10, 0.06), long)
    for k in range(3):
        x0 = 1.9 + 0.012 * k
        q = [(x0, STRANDS[3] - 0.045, 0.004), (x0 + 0.02, STRANDS[3] - 0.13, 0.02 * k), (x0 + 0.05 * k - 0.03, STRANDS[3] - 0.30 - 0.06 * k, 0.03), (x0 + 0.02 * k, STRANDS[3] - 0.44 - 0.05 * k, 0.05 - 0.03 * k)]
        tube(m, "W_Rural_Paint", curve(q, count=12), 0.0024, 5, (0.55, 0.20, 0.07), caps=False, tag="twine")
    foot_grass(m, rng, 0, 0.07, 80, 0.14, 0.34)


def wire_22(m, rng, long):
    # Rusty from top to bottom, driven in askew.
    t_post(m, rng, 1.30, lean=7, rusty=0.95, tip=False)
    s = (0.04, 0.10, 0.06, 0.08)
    wires(m, rng, s, long); caught_grass(m, rng, STRANDS[0], 0.6, 2.2, 30, 0.04, long); foot_grass(m, rng, 0, 0.02, 60, 0.12, 0.34)


def torn(m, rng, x, y, way, length, side):
    """A strand that has parted, curled back from its post as it was once on its reel: from (x, y), way +1 or -1 along the fence."""
    a = np.linspace(0, 1, int(60 * length / 1.0))
    q = np.stack([x + way * (0.02 + length * a + 0.10 * np.sin(a * 17) * a), y - (y - 0.03) * np.minimum(1, a * 1.5) ** 1.5 + 0.09 * np.abs(np.sin(a * 13)) * a, side * (0.32 * a ** 1.5 + 0.12 * np.cos(a * 17) * a)], 1)
    q[:, 1] = np.maximum(q[:, 1], 0.012)
    strand(m, rng, q)


def wire_broken(m, rng, long):
    wood_post(m, rng, 1.34, (0.074, 0.058), DARK, lean=17, checks=5, top="broken", staples=False)
    # The lowest two still hang from slot to slot; the third droops nearly to the ground; the top one has parted and curled back.
    wires(m, rng, (0.06, 0.22, 0.62, 0), long, skip=(3,))
    torn(m, rng, 0.0, STRANDS[3], 1, 0.95, 1)
    torn(m, rng, long, STRANDS[3], -1, 0.85, -0.6)
    foot_grass(m, rng, 0.0, 0.08, 120, 0.18, 0.4)


def wire_broken_2(m, rng, long):
    # Snapped at the ground, the post hangs askew in its own wires, and behind it all four have gone down to the grass.
    lean = 21.0
    wood_post(m, rng, 1.36, (0.078, 0.060), SILVER, lean=lean, checks=5, bark=0.1, lumps=0.12)
    log(m, [(-0.10, -0.10, 0.10), (-0.10, 0.05, 0.10), (-0.105, 0.15, 0.095)], 0.080, 0.072, rng, sides=18, checks=2, tone=DARK, ends=("none", "broken"), ground=0.0)
    for k, y in enumerate(STRANDS):
        held = math.tan(math.radians(lean)) * y
        low = 0.035 + 0.045 * k
        xs = np.array([0.0, 0.5 * held, held, held + 0.22, held + 0.62, 0.5 * long + 0.25, 0.70 * long, long - 0.24, long])
        ys = np.array([y, y, y, 0.66 * y, 0.24 * y + 0.05, low, 0.18 * y + 0.03, 0.74 * y, y])
        strand(m, rng, np.stack([xs, ys, np.array([0, 0, 0, 0.03, 0.12, 0.20, 0.13, 0.03, 0]) * (0.5 + 0.4 * k)], 1))
    foot_grass(m, rng, 0.0, 0.08, 130, 0.20, 0.42)


def wire_broken_3(m, rng, long):
    # Cut to let something through and never strung again: the post stands, all four strands lie curled at either side.
    wood_post(m, rng, 1.40, (0.080, 0.062), BROWN, lean=-5, checks=4, bark=0.25, staples=True)
    for k, (y, length, side) in enumerate(zip(STRANDS, (0.85, 1.05, 0.70, 1.20), (0.8, -0.7, -1.0, 0.9))):
        torn(m, rng, 0.0, y, 1, length, side)
        torn(m, rng, long, y, -1, 1.75 - length, -side)
    foot_grass(m, rng, 0.0, 0.08, 120, 0.18, 0.4)


def wire_end(m, rng, long):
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


WIRES = {"fence_wire_1": (201, wire_1), "fence_wire_2": (202, wire_2), "fence_wire_3": (203, wire_3), "fence_wire_4": (204, wire_4), "fence_wire_5": (205, wire_5), "fence_wire_6": (206, wire_6), "fence_wire_7": (209, wire_7),
         "fence_wire_8": (210, wire_8), "fence_wire_9": (211, wire_9), "fence_wire_10": (212, wire_10), "fence_wire_11": (213, wire_11), "fence_wire_12": (214, wire_12), "fence_wire_13": (215, wire_13), "fence_wire_14": (216, wire_14),
         "fence_wire_15": (217, wire_15), "fence_wire_16": (218, wire_16), "fence_wire_17": (219, wire_17), "fence_wire_18": (220, wire_18), "fence_wire_19": (221, wire_19), "fence_wire_22": (222, wire_22),
         "fence_wire_broken": (207, wire_broken), "fence_wire_broken_2": (223, wire_broken_2), "fence_wire_broken_3": (224, wire_broken_3), "fence_wire_end": (208, wire_end)}


def palette():
    with open(os.path.join(ROOT, "textures", "plants_palette.json"), encoding="utf-8") as f:
        return {k: v["v"] for k, v in json.load(f)["rows"].items()}


PALETTE = palette()

if __name__ == "__main__":
    wanted = sys.argv[1:]
    print("fences")
    book = os.path.join(OUT, "strands.json")
    lines = json.load(open(book)) if wanted and os.path.exists(book) else {}
    for name, (seed, how) in {**BUCKS, **WIRES}.items():
        if not wanted or name in wanted:
            RUNS.clear()
            (buck_panel if name in BUCKS else wire_panel)(name, seed, how)
            lines.pop(name, None)
            if RUNS:
                lines[name] = list(RUNS)
    with open(book, "w") as f:
        json.dump(lines, f, sort_keys=True)
    print(f"  strands.json: {sum(len(v) for v in lines.values())} strands of {len(lines)} panels, {sum(len(q) - 1 for v in lines.values() for q in v)} pieces")
