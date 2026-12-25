"""The drawbridge the stunt road jumps: python steel_bridge.py [near|far]. Writes SM_Drawbridge_<Near|Far>_<part>.glb with one origin, the point
on the ground under the middle of the gap (ORIGIN), axes as the world's.

Each side is a bascule leaf, frozen a little raised: two riveted plate girders over the old piers' places, floor beams and brackets, a steel deck
under the asphalt, a riveted kerb, pipe railings that have been hit; at its heel the trunnions, the toothed quadrants and the counterweight; behind
it the cast abutment that carries the first metres of the ramp; at the lip the white A-frame of the original as a laced tower with its ropes."""
import json, math, os, sys
import numpy as np
from steel_kit import *
import steel_ground

LIPS = {"Near": ((241.809, 3.656, 328.547), (251.993, 0.0, 300.566)), "Far": ((235.313, 3.549, 346.395), (224.091, 0.0, 377.226))}
ORIGIN = np.array([238.56, 0, 337.47]); _G = steel_ground.around(ORIGIN[0], ORIGIN[2], 62); ground = lambda p: float(_G(p[0] + ORIGIN[0], p[2] + ORIGIN[2]))
GREEN, WHITE, OLD, ROPE, YELLOW = (0.27, 0.40, 0.31), (0.92, 0.905, 0.85), (0.80, 0.79, 0.76), (0.20, 0.185, 0.165), (0.84, 0.56, 0.10)
mir = lambda pr: (pr[0] * (-1, 1), pr[1] * (-1, 1), pr[2], pr[3]); flip = lambda pr: (pr[0] * (1, -1), pr[1] * (1, -1), pr[2], pr[3])
MG, KERB, HEEL = 4.30, (5.50, 5.95), 19.35


LINES = []                               # the ropes as lines for the level (built.py steel): from, to, the sag in the middle, the radius; metres in the world


def leaf(tag, seed):
    A = Asset("SM_Drawbridge_" + tag, seed); rg = np.random.default_rng(seed + 90); lip, foot = (np.array(p) - ORIGIN * (1, 0, 1) for p in LIPS[tag]); b = unit(foot - lip); LEN = np.linalg.norm(foot - lip); c = unit(np.cross(b, UP)); n = np.cross(c, b); h_ = unit(b * (1, 0, 1)); P = lambda q, lat, h: lip + b * q + c * lat + n * h
    low = lambda q, lat: ground(P(q, lat, 0)); bar = lambda pr, q0, q1, lat, h, **k: sweep(pr, path_frames(np.array([P(q, lat, h) for q in np.linspace(q0, q1, max(2, int(abs(q1 - q0) / k.pop("step", 0.12)) + 1))]), n))          # x of the profile points away from the tower, y up
    line = lambda p0, p1, pitch: np.asarray(p0) + (np.asarray(p1) - np.asarray(p0)) * (np.linspace(0, 1, max(2, int(np.linalg.norm(np.asarray(p1) - np.asarray(p0)) / pitch) + 1)))[:, None]
    depth = lambda q: lerp(0.62, 1.02, smooth(0.0, 12.5, q)); TOP = -0.118
    X = lambda sd: -sd                     # the profile's x for "outwards" on side sd (sd = +1 is the tower's side)

    # ---- the main girders -------------------------------------------------------------------------------------------------------------
    A.group = "Leaf"; STIFF = np.arange(0.55, HEEL, 1.15); BEAMS = np.array([0.95, 3.25, 5.55, 7.85, 10.15, 12.45, 14.75, 17.05])
    for sd in (-1, 1):
        qs = np.linspace(0.12, HEEL, 60); qw = np.linspace(0.12, HEEL, 240)
        for f in (-1, 1): z = sd * MG + f * 0.0055; A.add(between([P(q, z, TOP) for q in qw], [P(q, z, TOP - depth(q)) for q in qw], 11, c * f), "W_Steel_Paint", GREEN, 0.0)
        for f in (-1, 1):                  # f: which face of the web
            for up in (0, 1):
                O = np.array([P(q, sd * MG + f * 0.0055, TOP - (0 if up else depth(q))) for q in qs]); pr = angle(0.115, 0.011, 0.04); pr = pr if -f > 0 else mir(pr); pr = flip(pr) if up else pr; A.add(sweep(pr, path_frames(O, n)), "W_Steel_Paint", GREEN, 0.02)
                k = np.arange(0.2, HEEL - 0.05, 0.105); R = [P(q, sd * MG + f * 0.0165, TOP - (0.062 if up else depth(q) - 0.062) + 0.018 * (-1) ** i) for i, q in enumerate(k)]; A.rivets(R, c * f, 0.021, GREEN, bleed=0.30, length=0.4)
                if not up: k = np.arange(0.2, HEEL - 0.05, 0.13); A.rivets([P(q, sd * MG + f * 0.066, TOP - depth(q) - 0.017) for q in k], -n, 0.021, GREEN, bleed=0.30, length=0.25)
            for q in STIFF:
                d = depth(q); lo, hi = P(q, sd * MG + f * 0.017, TOP - d + 0.012), P(q, sd * MG + f * 0.017, TOP - 0.012); pr = angle(0.080, 0.009, 0.04); fr = path_frames(line(lo, hi, 0.09), xdir=b); pr = pr if fr[2][0].dot(c * f) > 0 else flip(pr); A.add(sweep(pr, fr), "W_Steel_Paint", GREEN, 0.02); A.rivets(line(lo + b * 0.05 + c * f * 0.009 + n * 0.05, hi + b * 0.05 + c * f * 0.009 - n * 0.05, 0.10), c * f, 0.021, GREEN, bleed=0.25, length=0.3)
            for q in (6.7, 13.6):          # web splices
                d = depth(q); A.add(plate(rect(0.34, d - 0.26), 0.010, P(q, sd * MG + f * 0.0105, TOP - d / 2), b * f, n, 0.0015, 0.01, 0.12), "W_Steel_Paint", GREEN, 0.05); R = [P(q + x, sd * MG + f * 0.0155, TOP - d / 2 + y) for x in (-0.12, -0.05, 0.05, 0.12) for y in np.linspace(-(d / 2 - 0.18), d / 2 - 0.18, 6)]; A.rivets(R, c * f, 0.021, GREEN, bleed=0.3)
        A.add(sweep(flat(0.27, 0.017, 0.07), path_frames(np.array([P(q, sd * MG, TOP - depth(q) - 0.0085) for q in qs]), n)), "W_Steel_Paint", GREEN, 0.04)

    # ---- deck plate, stringers, floor beams, brackets ---------------------------------------------------------------------------------------
    A.add(grid(P(0.05, 5.50, TOP + 0.002), b, -c, HEEL - 0.05, 11.0, 77, 44, -n), "W_Steel_Paint", GREEN, 0.10)
    for lat in (-3.35, -2.40, -1.45, -0.50, 0.50, 1.45, 2.40, 3.35): A.add(bar(isection(0.200, 0.100, 0.006, 0.009, None), 0.10, HEEL, lat, TOP - 0.100, step=0.4), "W_Steel_Paint", GREEN, 0.04)
    for q in BEAMS:
        d = min(0.52, depth(q) - 0.23); y0 = TOP - 0.201; w = MG - 0.03; [A.add(between([P(q + f * 0.005, x, y0) for x in np.linspace(-w, w, 80)], [P(q + f * 0.005, x, y0 - d) for x in np.linspace(-w, w, 80)], 5, b * f), "W_Steel_Paint", GREEN, 0.0) for f in (-1, 1)]
        for f in (-1, 1):
            for up in (0, 1):
                fr = path_frames(np.array([P(q + f * 0.005, x, y0 - (0 if up else d)) for x in np.linspace(-w, w, 60)]), n); pr = angle(0.090, 0.010, None); pr = pr if fr[1][0].dot(b * f) > 0 else mir(pr); A.add(sweep(flip(pr) if up else pr, fr), "W_Steel_Paint", GREEN, 0.02); A.rivets(line(P(q + f * 0.0155, -w + 0.1, y0 - (0.052 if up else d - 0.052)), P(q + f * 0.0155, w - 0.1, y0 - (0.052 if up else d - 0.052)), 0.125), b * f, 0.020, GREEN, bleed=0.22, length=0.3)
            A.rivets(line(P(q + f * 0.055, -w + 0.15, y0 - d - 0.0005), P(q + f * 0.055, w - 0.15, y0 - d - 0.0005), 0.15), -n, 0.020, GREEN, bleed=0.2, length=0.2)
        for sd in (-1, 1):
            for f in (-1, 1): lo, hi = P(q + f * 0.0055, sd * (MG - 0.008), y0 - d + 0.02), P(q + f * 0.0055, sd * (MG - 0.008), y0 - 0.02); fr = path_frames(line(lo, hi, 0.1), xdir=-c * sd); pr = angle(0.085, 0.010); pr = pr if fr[2][0].dot(b * f) > 0 else flip(pr); A.add(sweep(pr, fr), "W_Steel_Paint", GREEN, 0.03); A.rivets(line(lo - c * sd * 0.05 + b * f * 0.010, hi - c * sd * 0.05 + b * f * 0.010, 0.11), b * f, 0.020, GREEN, bleed=0.2)
            # The bracket that carries kerb and railing: a tapered web between angles, bolted through the girder.
            z = sd * c; bw = [(MG + 0.02, TOP - 0.02), (5.84, TOP - 0.02), (5.84, TOP - 0.20), (MG + 0.02, TOP - 0.62 * depth(q) / 0.8)]; A.add(plate(bw, 0.010, lip + b * q, z, n, 0.001, 0, 0.13), "W_Steel_Paint", GREEN, 0.02)
            for f in (-1, 1):
                for (x0, h0), (x1, h1), up in (((MG + 0.02, TOP - 0.02), (5.84, TOP - 0.02), 1), ((MG + 0.02, bw[3][1]), (5.84, TOP - 0.20), 0)):
                    fr = path_frames(line(P(q + f * 0.005, sd * x0, h0), P(q + f * 0.005, sd * x1, h1), 0.2), n); pr = angle(0.064, 0.008); pr = pr if fr[1][0].dot(b * f) > 0 else mir(pr); A.add(sweep(flip(pr) if up else pr, fr), "W_Steel_Paint", GREEN, 0.03); s_ = -0.036 if up else 0.036; A.rivets(line(P(q + f * 0.0135, sd * (x0 + 0.08), h0 + s_), P(q + f * 0.0135, sd * (x1 - 0.05), h1 + s_), 0.12), b * f, 0.019, GREEN, bleed=0.22)
    # Wind bracing under the leaf.
    for q0, q1 in zip(BEAMS[:-1:2], BEAMS[1::2]):
        for sd in (-1, 1): h0, h1 = TOP - depth(q0) + 0.05, TOP - depth(q1) + 0.05; A.add(beam(angle(0.076, 0.008), P(q0, sd * (MG - 0.1), h0 + 0.02 * sd), P(q1, -sd * (MG - 0.1), h1 + 0.02 * sd), n, 0.4), "W_Steel_Paint", GREEN, 0.05)

    # ---- kerb, fascia, its rivets ---------------------------------------------------------------------------------------------------------
    cut = [0.03, 6.70, 13.10, HEEL - 0.02]
    for sd in (-1, 1):
        for i, (q0, q1) in enumerate(zip(cut[:-1], cut[1:])):
            g = 0.006; prof = polygon([(-0.225, -0.375), (0.225, -0.375), (0.225, 0.0), (-0.225, 0.0)], 0.012, None, 0.045, 0.02); k = bar(prof, q0 + g, q1 - g, sd * 5.725, 0.28, step=0.09); inner = np.sum(k.n * (-c * sd), 1) > 0.5; s = k.uv; z = np.stack([s[:, 0] * 0.55, s[:, 1] * 14, np.full(len(s), 7.0 * i + sd)], 1); rub = smooth(0.10, 0.60, vnoise(z, seed) + 0.45 * vnoise(z * np.array([5, 2.3, 1]), seed + 1)) * inner; scrape = smooth(0.25, 0.6, vnoise(z * np.array([2.1, 1.7, 1]) + 40, seed + 2) + 0.4 * vnoise(z * np.array([13.0, 4, 1]), seed + 3)) * (0.25 + 0.75 * inner)
            tint = lerp(np.tile(GREEN, (len(s), 1)), np.array([0.62, 0.60, 0.53]), (0.6 * scrape)[:, None]); tint = lerp(tint, np.array([0.035, 0.034, 0.033]), (0.72 * rub)[:, None]); A.add(k, "W_Steel_Paint", tint, 0.62 * scrape)
            for h, pitch in ((0.235, 0.15), (-0.050, 0.15)): A.rivets(line(P(q0 + 0.08, sd * 5.951, h), P(q1 - 0.08, sd * 5.951, h), pitch), c * sd, 0.021, GREEN, bleed=0.35, length=0.35)
            A.rivets(line(P(q0 + 0.08, sd * 5.545, 0.281), P(q1 - 0.08, sd * 5.545, 0.281), 0.30), n, 0.019, GREEN, bleed=0.0); A.rivets(line(P(q0 + 0.08, sd * 5.905, 0.281), P(q1 - 0.08, sd * 5.905, 0.281), 0.30), n, 0.019, GREEN, bleed=0.0)
        for q in np.r_[BEAMS, (BEAMS[1:] + BEAMS[:-1]) / 2]:          # cover angles on the fascia at each bracket
            lo, hi = P(q, sd * 5.952, -0.090), P(q, sd * 5.952, 0.272); A.add(plate(rect(0.10, 0.36), 0.009, (lo + hi) / 2 + c * sd * 0.004, b * sd, n, 0.0015, 0.01, 0.12), "W_Steel_Paint", GREEN, 0.05); A.rivets([lo + (hi - lo) * t + b * x + c * sd * 0.009 for t in (0.15, 0.5, 0.85) for x in (-0.028, 0.028)], c * sd, 0.021, GREEN, bleed=0.35)

    # ---- the lip: end beam, armour, lock castings; the far one has been hit ------------------------------------------------------------------
    A.group = "Lip"; xs = np.linspace(-5.90, 5.90, 190); hb = np.interp(np.abs(xs), [4.62, 5.90], [-0.76, -0.44]); k = join([between([P(0.045 + f * 0.007, x, -0.125) for x in xs], [P(0.045 + f * 0.007, x, h) for x, h in zip(xs, hb)], 11, b * f) for f in (-1, 1)] + [between([P(0.038, x, h) for x, h in zip(xs, hb)], [P(0.052, x, h) for x, h in zip(xs, hb)], 1, -n)]); L_ = (k.v - lip) @ np.array([b, c, n]).T; dent = np.zeros(len(k.v))
    for _ in range(11 if tag == "Far" else 4): x, y, r = rg.uniform(-4.6, 4.6), rg.uniform(-0.62, -0.15), rg.uniform(0.18, 0.60); dent += rg.uniform(0.012, 0.052) * np.exp(-(((L_[:, 1] - x) / r) ** 2 + ((L_[:, 2] - y) / (r * 0.6)) ** 2))
    k.v = k.v + b * dent[:, None]; scr = smooth(0.012, 0.05, dent) * (0.55 + 0.45 * vnoise(L_ * np.array([1, 2.0, 40.0]), seed)); A.add(k, "W_Steel_Paint", lerp(np.tile(GREEN, (len(k.v), 1)), np.array([0.08, 0.075, 0.07]), (0.45 * np.clip(scr, 0, 1))[:, None]), 0.75 * np.clip(scr, 0, 1))
    nose = beam(polygon([(0, 0), (0.16, 0), (0.16, -0.020), (0.024, -0.020), (0.024, -0.17), (0, -0.17)], 0.004, 0.012, 0.03), P(0.0, -5.49, -0.004), P(0.0, 5.49, -0.004), n, 0.07); q_ = (nose.v - lip) @ np.array([b, c, n]).T; nose.v = nose.v + (b * (0.010 * np.clip(vnoise(q_ * np.array([0, 1.7, 0]), seed + 4) + 0.3 * vnoise(q_ * np.array([0, 7.0, 3]), seed + 5), 0, 1))[:, None] - n * (0.012 * np.clip(vnoise(q_ * np.array([0, 1.1, 0]) + 9, seed + 6), 0, 1))[:, None]); A.add(nose, "W_Steel_Paint", (0.30, 0.28, 0.25), 0.55); A.rivets(line(P(-0.001, -5.4, -0.10), P(-0.001, 5.4, -0.10), 0.22), -b, 0.024, (0.30, 0.28, 0.25), wear=0.5)
    A.rivets(line(P(0.037, -5.75, -0.40), P(0.037, 5.75, -0.40), 0.16), -b, 0.021, GREEN); A.rivets(line(P(0.037, -4.55, -0.715), P(0.037, 4.55, -0.715), 0.125), -b, 0.021, GREEN); fr = path_frames(line(P(0.036, -4.6, -0.76), P(0.036, 4.6, -0.76), 0.15), n); A.add(sweep(mir(angle(0.09, 0.010)) if fr[1][0].dot(b) > 0 else angle(0.09, 0.010), fr), "W_Steel_Paint", GREEN, 0.06)
    for lat in np.linspace(-5.2, 5.2, 9): y0 = -0.735 if abs(lat) < 4.6 else -0.56; A.add(plate(rect(0.075, -0.18 - y0), 0.010, P(0.032, lat, (y0 - 0.18) / 2), c, n, 0.0015, 0.01, 0.12), "W_Steel_Paint", GREEN, 0.05); A.rivets(line(P(0.026, lat, y0 + 0.05), P(0.026, lat, -0.23), 0.11), -b, 0.021, GREEN)
    for lat in (-1.95, 1.95):              # centre lock: a guide casting and the worn bar in it
        A.add(plate([(-0.20, -0.17), (0.20, -0.17), (0.20, 0.10), (0.12, 0.17), (-0.12, 0.17), (-0.20, 0.10)], 0.085, P(-0.010, lat, -0.43), c, n, 0.008, 0.012, 0.08), "W_Steel_Paint", (0.22, 0.20, 0.18), 0.40); A.add(plate(rect(0.17, 0.10), 0.10, P(-0.028, lat, -0.43), c, n, 0.004, 0.01), "W_Steel_Paint", (0.12, 0.11, 0.10), 0.55); A.bolts([P(-0.053, lat + x, -0.43 + y) for x in (-0.155, 0.155) for y in (-0.12, 0.09)], -b, 0.024, "W_Steel_Paint", (0.2, 0.18, 0.16), bleed=0.6, wear=0.4)
    for lat, w in ((-3.6, 0.9), (0.0, 1.3), (3.5, 0.8)): A.add(plate(rect(w, 0.10), 0.012, P(0.020, lat + rg.normal(0, 0.2), -0.26), c, n, 0.002, 0.012, 0.08), "W_Steel_Paint", YELLOW, 0.12)

    # ---- railings --------------------------------------------------------------------------------------------------------------------------
    A.group = "Rail"; end = LEN - 3.95
    for sd in (-1, 1):
        hits = [(rg.uniform(1.5, end - 1.5), rg.uniform(0.05, 0.17) * (1 if rg.random() < 0.8 else -0.5), rg.uniform(0.35, 0.9), rg.uniform(-0.10, 0.02)) for _ in range(5)]; out = lambda q: sum(a * np.exp(-np.abs((q - x) / w) ** 1.6) for x, a, w, _ in hits); drop = lambda q: sum(e * np.exp(-np.abs((q - x) / (w * 1.3)) ** 1.8) for x, a, w, e in hits); posts = np.arange(0.35, end + 0.1, 1.92); rz = lambda q, h: P(q, sd * (5.690 + out(q) * (h - 0.28) / 0.8), h + drop(q) * (h - 0.28) / 0.8)
        for h, r, seg in ((1.08, 0.045, 16), (0.69, 0.030, 12)):
            joints = [0.10] + [x for x in np.arange(6.0 + 0.5 * (h > 1), end - 1, 6.1)] + [end]
            for q0, q1 in zip(joints[:-1], joints[1:]):
                q = np.linspace(q0 + 0.003, q1 - 0.003, int((q1 - q0) / 0.075)); O = np.array([rz(x, h) for x in q]) + 0.0025 * np.stack([fbm(np.c_[q * 0.8, q * 0 + h, q * 0 + sd * 3 + i], 2, seed + i) for i in range(3)], 1); A.add(pipe(O, r, seg, True), "W_Steel_Paint", WHITE, 0.05); m = rz(q0, h)
                if q0 > 0.2: A.add(tube(rz(q0 - 0.07, h), rz(q0 + 0.07, h), r + 0.006, seg, 0.05, True), "W_Steel_Paint", WHITE, 0.15)
            A.add(pipe(np.array([rz(0.10, h) + (rz(0.10, h) - rz(0.18, h)) * t for t in (0, 0.3)]), r * 1.02, seg, True), "W_Steel_Paint", WHITE, 0.3)
        for q in posts:
            s = 0.0; f0 = P(q, sd * 5.790, 0.28); f1 = P(q, sd * (5.790 + out(q) * 1.12), 1.17 + drop(q)); mid = P(q, sd * (5.790 + out(q) * 0.35), 0.70 + drop(q) * 0.4); O = np.array([f0, lerp(f0, mid, 0.5), mid, lerp(mid, f1, 0.55), f1]); A.add(sweep(isection(0.100, 0.080, 0.006, 0.008, 0.05), path_frames(O, xdir=b)), "W_Steel_Paint", WHITE, 0.06); A.add(plate(rect(0.11, 0.13), 0.006, f1 + n * 0.003, b, c, 0.001, 0.008), "W_Steel_Paint", WHITE, 0.15)
            A.add(plate(rect(0.17, 0.20), 0.013, f0 + n * 0.0065, b, c, 0.002, 0.012), "W_Steel_Paint", WHITE, 0.18); A.bolts([f0 + b * x + c * y + n * 0.013 for x in (-0.06, 0.06) for y in (-0.075, 0.075)], n, 0.016, "W_Steel_Galv", OLD, nut=True, bleed=0.0, wear=0.4); A.rust([f0 + c * sd * 0.10 + b * x for x in (-0.06, 0.0, 0.06)], 0.6, 0.03, 0.45)
            for h, r in ((1.08, 0.045), (0.69, 0.030)):          # U-bolts round the rails
                m = rz(q, h)
                for x in (-0.024, 0.024): t = np.linspace(-np.pi / 2, np.pi / 2, 7); u = m + b * x + (-c * sd) * ((r + 0.005) * np.cos(t))[:, None] + n * ((r + 0.005) * np.sin(t))[:, None]; u = np.concatenate([[u[0] + c * sd * 0.05], u, [u[-1] + c * sd * 0.05]]); A.add(pipe(u, 0.005, 6), "W_Steel_Galv", OLD, 0.2)

    # ---- the heel: trunnions, quadrants, counterweight, the piers of old -------------------------------------------------------------------
    A.group = "Heel"; T0 = 15.90; HT = -0.66
    for sd in (-1, 1):
        pin = P(T0, sd * MG, HT); g = ground(pin); z = c * sd; side = np.cross(UP, z); A.add(tube(pin - z * 0.52, pin + z * 0.56, 0.115, 26, 0.1, True), "W_Steel_Paint", (0.24, 0.22, 0.20), 0.30)
        for f in (-1, 1): A.add(lathe([(0.34, 0), (0.34, 0.030), (0.34, 0.030), (0.21, 0.036), (0.19, 0.085), (0.19, 0.085), (0.115, 0.085)], 36).moved(pin + z * f * 0.006, b, np.cross(z * f, b), z * f), "W_Steel_Paint", GREEN, 0.08); th = np.arange(12) * np.pi / 6; A.bolts(pin + z * f * 0.036 + (np.cos(th)[:, None] * b + np.sin(th)[:, None] * n) * 0.275, z * f, 0.026, "W_Steel_Paint", GREEN, bleed=0.4)
        q = cast(plate(rect(1.20, 1.60), 0.95, np.array([pin[0], g + 0.20 - 0.475, pin[2]]), z, side, 0.02, 0.05, 0.12), seed + 20 + sd, 0.004, 0.05, 0.16); A.add(q, "W_Steel_Concrete", (0.95, 0.94, 0.91), dirt=1.4); y0 = g + 0.20; hh = pin[1] - y0
        for x in (-0.40, 0.43):            # bearing stands
            k = np.array([pin[0], y0, pin[2]]) + z * x; prof = [(-0.42, 0.045), (0.42, 0.045), (0.24, hh * 0.72), (0.21, hh + 0.05), (0.14, hh + 0.19), (-0.14, hh + 0.19), (-0.21, hh + 0.05), (-0.24, hh * 0.72)]; A.add(plate(prof, 0.050, k, side, UP, 0.004, 0.015, 0.12), "W_Steel_Paint", GREEN, 0.10); A.add(plate(rect(1.02, 0.30), 0.045, k + UP * 0.0225, side, z, 0.003, 0.015, 0.12), "W_Steel_Paint", GREEN, 0.22); A.add(plate(rect(0.34, 0.20), 0.05, k + UP * hh, side, z, 0.004, 0.01), "W_Steel_Paint", GREEN, 0.12)
            A.add(lathe([(0.19, -0.075), (0.19, 0.075), (0.19, 0.075), (0.115, 0.075)], 26).moved(k + UP * hh, side, UP, np.cross(side, UP)), "W_Steel_Paint", GREEN, 0.10); A.bolts([k + UP * 0.045 + side * a + z * e for a in (-0.44, -0.30, 0.30, 0.44) for e in (-0.10, 0.10)], UP, 0.028, "W_Steel_Galv", OLD, nut=True, bleed=0.0, wear=0.5); A.rust([k + UP * 0.03 + side * a + z * e for a in (-0.44, 0.44) for e in (-0.12, 0.12)], 0.9, 0.04, 0.3)
            for a in (-0.16, 0.16): A.add(plate([(0.0, 0.0), (0.13, 0.0), (0.025, hh * 0.66), (0.0, hh * 0.66)], 0.022, k + UP * 0.045 + side * a + z * 0.024, z, UP, 0.002, 0.008), "W_Steel_Paint", GREEN, 0.08); A.add(plate([(0.0, 0.0), (-0.13, 0.0), (-0.025, hh * 0.66), (0.0, hh * 0.66)], 0.022, k + UP * 0.045 + side * a - z * 0.024, z, UP, 0.002, 0.008), "W_Steel_Paint", GREEN, 0.08)
        # The toothed quadrant outside the girder and its pinion.
        R0 = min(0.86, pin[1] - g - 0.30); a0, a1 = math.radians(-168), math.radians(-42); arc = np.linspace(a0, a1, 26); dirq = lambda a, r: b * (math.cos(a) * r) + n * (math.sin(a) * r); web = [(0.12 * math.cos(a), 0.12 * math.sin(a)) for a in (a1 + 0.3, math.pi / 2, a0 - 0.3)] + [((R0 - 0.05) * math.cos(a), (R0 - 0.05) * math.sin(a)) for a in arc]; Q = pin + z * 0.21; A.add(plate(web, 0.028, Q, b, n, 0.002, 0.012, 0.12), "W_Steel_Paint", GREEN, 0.08)
        ring = [((R0 - 0.07) * math.cos(a), (R0 - 0.07) * math.sin(a)) for a in arc[::-1]]; N_ = 30; pts = []
        for i in range(N_): u = a0 + (a1 - a0) * (i + 0.5) / N_; da = (a1 - a0) / N_; pts += [((R0 + r) * math.cos(u + da * f), (R0 + r) * math.sin(u + da * f)) for f, r in ((-0.36, 0), (-0.17, 0.052), (0.17, 0.052), (0.36, 0))]
        A.add(plate(pts + ring, 0.11, Q, b, n, 0.003, 0.0), "W_Steel_Paint", (0.10, 0.09, 0.075), 0.35); pc = Q + dirq(math.radians(-58), R0 + 0.150)
        if pc[1] - g > 0.12: gear = [((0.125 + (0.045 if k % 4 in (1, 2) else 0)) * math.cos(k * math.pi / 24), (0.125 + (0.045 if k % 4 in (1, 2) else 0)) * math.sin(k * math.pi / 24)) for k in range(48)]; A.add(plate(gear, 0.13, pc, b, n, 0.003, 0.0), "W_Steel_Paint", (0.10, 0.09, 0.075), 0.35); A.add(tube(pc - z * 0.10, pc + z * 0.34, 0.045, 14, 0.1, True), "W_Steel_Paint", (0.24, 0.22, 0.20), 0.3); A.add(plate(rect(0.34, 0.36), 0.24, np.array([pc[0], g + 0.28, pc[2]]) + z * 0.30, side, UP, 0.02, 0.012, 0.09), "W_Steel_Paint", GREEN, 0.08)
    # Counterweight: a riveted box full of concrete between the girders' tails.
    q0, q1 = 16.85, HEEL - 0.05; bot = max(-1.28, max(low(q, lat) for q in (q0, q1) for lat in (-3.5, 3.5)) - P(q1, 0, 0)[1] + 0.12); mid = (q0 + q1) / 2; hh = -0.36 - bot
    for lat in (-3.55, 3.55): A.add(plate(rect(q1 - q0, hh), 0.012, P(mid, lat, (bot - 0.36) / 2), b, n, 0.0015, 0.01, 0.13), "W_Steel_Paint", GREEN, 0.10)
    for q, f in ((q0, -1), (q1, 1)): A.add(plate(rect(7.10, hh), 0.012, P(q, 0, (bot - 0.36) / 2), c, n, 0.0015, 0.01, 0.15), "W_Steel_Paint", GREEN, 0.10); [A.rivets(line(P(q + f * 0.006, -3.45, h), P(q + f * 0.006, 3.45, h), 0.12), b * f, 0.021, GREEN, bleed=0.35) for h in (bot + 0.05, -0.41)]; [A.rivets(line(P(q + f * 0.006, x, bot + 0.08), P(q + f * 0.006, x, -0.44), 0.12), b * f, 0.021, GREEN, bleed=0.35) for x in np.linspace(-3.5, 3.5, 7)]
    A.add(plate(rect(q1 - q0, 7.1), 0.014, P(mid, 0, bot), b, c, 0.0015, 0.01, 0.3), "W_Steel_Paint", GREEN, 0.25)

    # The pier near the lip: cast, a steel shoe under each girder, on the old footprint.
    A.group = "Pier"
    for sd in (-1, 1):
        q = 2.0; top = P(q, sd * MG, TOP - depth(q) - 0.017); g = ground(top); z = c * sd; side = np.cross(UP, z); y1 = top[1] - 0.20; o = np.array([top[0], 0, top[2]]); W2, D2 = 0.60, 0.80; ring = [(-W2, -D2), (W2, -D2), (W2, D2), (-W2, D2)]
        for i in range(4): p0, p1 = np.array(ring[i]), np.array(ring[(i + 1) % 4]); d = p1 - p0; e = np.array([d[1], -d[0]]) / np.linalg.norm(d); f3 = lambda p: o + z * p[0] + side * p[1] + UP * y1; k = np.array([f3(p0 + d * t) for t in np.linspace(0, 1, 5)]); S = wall(A, k, g - 0.5, z * e[0] + side * e[1], seed + 30 + i + sd * 7, joint=0, dx=0.06, dy=0.075, chip=0.05, cracks=1 if i % 2 else 0, first=0, tint=(0.95, 0.94, 0.91), u0=1.1 * i + seed * 0.7 + sd)
        A.add(cast(plate(rect(2 * W2 - 0.016, 2 * D2 - 0.016), 0.03, o + UP * (y1 - 0.015), z, side, 0.012, 0.04, 0.10), seed + 40 + sd, 0.003, 0.02, 0.2), "W_Steel_Concrete", (0.93, 0.92, 0.89), dirt=1.5)
        A.add(plate(rect(0.62, 0.70), 0.040, o + UP * (y1 + 0.020), z, side, 0.003, 0.012, 0.12), "W_Steel_Paint", GREEN, 0.35); A.add(plate([(-0.24, 0), (0.24, 0), (0.15, 0.135), (-0.15, 0.135)], 0.46, o + UP * (y1 + 0.040), side, UP, 0.006, 0.012, 0.12), "W_Steel_Paint", GREEN, 0.22); A.bolts([o + UP * (y1 + 0.040) + z * a * 0.25 + side * e * 0.29 for a in (-1, 1) for e in (-1, 1)], UP, 0.030, "W_Steel_Galv", OLD, nut=True, bleed=0.0, wear=0.6); A.rust([o + UP * (y1 + 0.01) + z * a * 0.33 + side * e for a in (-1, 1) for e in (-0.3, 0, 0.3)] + [o + UP * (y1 + 0.01) + z * a * 0.602 + side * e for a in (-1, 1) for e in rg.uniform(-0.6, 0.6, 3)], 0.8, 0.05, 1.2)

    # ---- the abutment: a cast ramp with wing walls and kerbs ---------------------------------------------------------------------------------
    A.group = "Abutment"; q = np.linspace(HEEL + 0.05, LEN + 0.6, 90); rise = smooth(LEN + 0.55, LEN - 1.0, q)
    for sd in (-1, 1):
        top = np.array([P(x, sd * KERB[1], 0.28 * r - 0.012 if r < 1 else 0.28) for x, r in zip(q, rise)]); gr = np.array([low(x, sd * KERB[1]) for x in q]); S = wall(A, top, gr - 0.5, c * sd, seed + 50 + sd, joint=2.44, cracks=6, chip=0.05, dx=0.085, dy=0.09, u0=seed * 1.3 + sd * 2)
        for x in rg.uniform(1.0, LEN - HEEL - 5, 5): crust(A, S, x, rg.uniform(0.28, 0.34), rg.uniform(0.25, 0.7), int(rg.integers(1 << 30)), rg.uniform(0.03, 0.08))
        rows = [(5.50, lambda r: -0.10), (5.50, lambda r: 0.262 * r - 0.012), (5.518, lambda r: 0.28 * r - 0.012 * (r < 1)), (5.60, lambda r: 0.28 * r - 0.012 * (r < 1)), (5.725, lambda r: 0.28 * r - 0.012 * (r < 1)), (5.86, lambda r: 0.28 * r - 0.012 * (r < 1)), (5.945, lambda r: 0.28 * r - 0.012 * (r < 1))]; V = np.array([[P(x, sd * lat, h(r)) for lat, h in rows] for x, r in zip(q, rise)]); m, k = len(rows), len(q); N = np.tile(n, (k, m, 1)); N[:, :2] = -c * sd; run = np.r_[0, np.cumsum(np.linalg.norm(np.diff(V[0], axis=0), axis=1))]; idx = (np.arange(k - 1)[:, None] * m + np.arange(m - 1)).ravel(); e = np.zeros((k, m)); e[:, 1:3] = 1; e[:, 6] = 0.0
        A.add(cast(subdivide(Part(V, N, np.stack(np.broadcast_arrays(q[:, None] + sd * 3.0, run[None]), -1), np.concatenate([np.stack([idx, idx + 1, idx + m + 1], 1), np.stack([idx, idx + m + 1, idx + m], 1)]), e), 0.10), seed + 60 + sd, 0.004, 0.055, 0.16), "W_Steel_Concrete", (0.96, 0.95, 0.92), dirt=1.2)
        # The kerb's end at the joint with the steel, and the plate over it.
        e0 = P(HEEL + 0.05, sd * 5.725, 0.0); A.add(cast(plate(rect(0.45, 1.6), 0.03, e0 - n * 0.52 + b * 0.012, c, n, 0.004, 0.03, 0.12), seed + 70 + sd, 0.002), "W_Steel_Concrete", (0.9, 0.89, 0.86), dirt=1.4)
    nb = 60; top = np.array([P(HEEL + 0.05, x, -0.10) for x in np.linspace(-5.52, 5.52, nb)]); wall(A, top, min(low(HEEL, x) for x in (-5.5, 0, 5.5)) - 0.4, -h_, seed + 80, joint=2.76, first=1.38, cracks=3, u0=seed * 0.9)
    A.add(beam(angle(0.10, 0.012), P(HEEL + 0.07, -5.49, -0.012), P(HEEL + 0.07, 5.49, -0.012), n, 0.15), "W_Steel_Paint", (0.30, 0.28, 0.25), 0.6)

    # ---- the tower ---------------------------------------------------------------------------------------------------------------------------
    A.group = "Tower"; base = lip * (1, 0, 1) + c * 8.10; g = min(ground(base + h_ * x) for x in (-2.7, 0, 2.7)); head = lip[1] + 10.55; gy = max(ground(base + h_ * x) for x in (-2.7, 0, 2.7)) + 0.26; poly = rect(5.40, gy - g + 0.5); A.add(cast(plate(poly, 0.62, base + UP * ((gy + g - 0.5) / 2), h_, UP, 0.02, 0.05, 0.13), seed + 100, 0.004, 0.05, 0.16), "W_Steel_Concrete", (0.95, 0.94, 0.91), dirt=1.4); LEG = {}
    for s in (-1, 1):
        p0, p1 = base + h_ * s * 2.36 + UP * (gy + 0.10), base + h_ * s * 0.36 + UP * head; LEG[s] = laced(A, p0, p1, 0.50, 0.36, h_, seed + s, 0.080, 0.010, WHITE, 0.44); L_ = np.linalg.norm(p1 - p0); d = unit(p1 - p0)
        A.add(plate(rect(0.70, 0.60), 0.040, base + h_ * s * 2.34 + UP * (gy + 0.050), h_, c, 0.003, 0.012, 0.12), "W_Steel_Paint", WHITE, 0.25); A.add(cast(plate(rect(0.74, 0.618), 0.03, base + h_ * s * 2.34 + UP * (gy + 0.015), h_, c, 0.004, 0.02, 0.12), seed + 104 + s, 0.003), "W_Steel_Concrete", (0.88, 0.87, 0.84)); O = [base + h_ * (s * 2.34 + x) + c * y + UP * (gy + 0.070) for x in (-0.30, 0.30) for y in (-0.24, 0, 0.24)]; A.bolts(O, UP, 0.032, "W_Steel_Galv", OLD, nut=True, bleed=0.0, wear=0.5); A.rust(np.array(O) - UP * 0.03, 0.7, 0.04, 0.35)
        for f in (-1, 1): A.add(plate([(-0.32, 0), (0.32, 0), (0.24, 0.52), (-0.24, 0.52)], 0.014, base + h_ * s * 2.33 + c * f * 0.262 + UP * (gy + 0.07), h_, UP, 0.002, 0.012, 0.12), "W_Steel_Paint", WHITE, 0.10); A.rivets([base + h_ * (s * 2.33 + x) + c * f * 0.269 + UP * (gy + 0.07 + y) for x in (-0.19, -0.06, 0.06, 0.19) for y in (0.10, 0.22, 0.34, 0.46)], c * f, 0.021, WHITE, bleed=0.4)
    mid = lambda s, t: base + h_ * s * lerp(2.36, 0.36, t) + UP * lerp(gy + 0.10, head, t)
    for t, w, w2 in ((0.55, 0.36, 0.30), (0.24, 0.32, 0.30)):          # ties between the legs, with knees
        a_, b_ = mid(-1, t) + h_ * 0.20, mid(1, t) - h_ * 0.20; laced(A, a_, b_, w, w, UP, seed + int(t * 9), 0.064, 0.008, WHITE, 0.34, 0.16)
        for s in (-1, 1):
            m = mid(s, t)
            for f in (-1, 1): A.add(plate([(-0.34, -0.36), (0.16, -0.46), (0.42, -0.17), (0.42, 0.17), (0.02, 0.46), (-0.10, 0.36)], 0.012, m + c * f * (0.232 - 0.06 * t), h_ * -s, UP, 0.002, 0.012, 0.12), "W_Steel_Paint", WHITE, 0.05); A.rivets([m + c * f * (0.238 - 0.06 * t) - h_ * s * x + UP * y for x, y in ((-0.12, -0.28), (-0.06, -0.14), (0.0, 0.0), (0.05, 0.14), (0.09, 0.28), (0.10, -0.34), (0.14, -0.2), (0.18, 0.2), (0.24, -0.1), (0.24, 0.1), (0.35, -0.12), (0.35, 0.12), (0.35, 0.0))], c * f, 0.021, WHITE, bleed=0.4)
    for f in (-1, 1):                          # crossed rods above and below the main tie
        for t0, t1 in ((0.27, 0.51),): A.add(tube(mid(-1, t0) + c * f * 0.12 + h_ * 0.15, mid(1, t1) + c * f * 0.12 - h_ * 0.15, 0.013, 8, 0.4), "W_Steel_Paint", WHITE, 0.10); A.add(tube(mid(1, t0) + c * f * 0.09 - h_ * 0.15, mid(-1, t1) + c * f * 0.09 + h_ * 0.15, 0.013, 8, 0.4), "W_Steel_Paint", WHITE, 0.10)
    # The head: side plates, two sheaves on their shafts, a cap; the ladder up one leg.
    HD = base + UP * (head + 0.42); sheave = []
    for f in (-1, 1): A.add(plate([(-0.62, -0.62), (0.62, -0.62), (0.86, 0.05), (0.62, 0.44), (-0.62, 0.44), (-0.86, 0.05)], 0.016, HD + c * f * 0.215, h_, UP, 0.002, 0.012, 0.12), "W_Steel_Paint", WHITE, 0.06); A.rivets([HD + c * f * 0.223 + h_ * x + UP * y for x in np.linspace(-0.56, 0.56, 9) for y in (-0.56, 0.38)] + [HD + c * f * 0.223 + h_ * x + UP * y for x in (-0.50, -0.36, 0.36, 0.50) for y in (-0.44, -0.32)], c * f, 0.021, WHITE, bleed=0.45)
    for s in (-1, 1):
        o = HD + h_ * s * 0.40 + UP * 0.10; R_ = 0.36; A.add(lathe([(0.10, -0.055), (R_ - 0.05, -0.030), (R_ - 0.04, -0.055), (R_ + 0.03, -0.055), (R_ + 0.03, -0.055), (R_ + 0.03, -0.040), (R_ + 0.03, -0.040), (R_, -0.012), (R_, 0.012), (R_ + 0.03, 0.040), (R_ + 0.03, 0.040), (R_ + 0.03, 0.055), (R_ + 0.03, 0.055), (R_ - 0.04, 0.055), (R_ - 0.05, 0.030), (0.10, 0.055)], 40).moved(o, h_, UP, np.cross(h_, UP)), "W_Steel_Paint", (0.20, 0.19, 0.17), 0.35); A.add(tube(o - c * 0.29, o + c * 0.29, 0.05, 16, 0.1, True), "W_Steel_Paint", (0.24, 0.22, 0.20), 0.3); sheave.append((o, R_))
        for f in (-1, 1): A.add(plate(rect(0.26, 0.24), 0.06, o + c * f * 0.253, h_, UP, 0.006, 0.012), "W_Steel_Paint", WHITE, 0.10); A.bolts([o + c * f * 0.283 + h_ * x + UP * y for x in (-0.09, 0.09) for y in (-0.08, 0.08)], c * f, 0.020, "W_Steel_Galv", OLD, bleed=0.6)
    A.add(plate(rect(1.40, 0.56), 0.012, HD + UP * 0.47, h_, c, 0.002, 0.012, 0.15), "W_Steel_Paint", WHITE, 0.10); A.add(lathe([(0.055, 0), (0.055, 0.09), (0.055, 0.09), (0.045, 0.13), (0.025, 0.155), (0.0, 0.165)], 16).moved(HD + UP * 0.476, h_, -c, UP), "W_Steel_Lens", (0.45, 0.015, 0.01), vary=0, flat=True)
    lx = lambda t: mid(-1, t) - h_ * (lerp(0.25, 0.18, t) + 0.16)
    for f in (-1, 1): A.add(beam(flat(0.05, 0.010), lx(0.03) + c * f * 0.20, lx(0.99) + c * f * 0.20, step=0.25, xdir=h_), "W_Steel_Paint", WHITE, 0.08); [A.add(beam(flat(0.05, 0.008), lx(t) + c * f * 0.20, lx(t) + c * f * 0.20 + h_ * 0.17, step=0.2, xdir=UP), "W_Steel_Paint", WHITE, 0.08) for t in np.linspace(0.05, 0.97, 7)]
    A.add(instances(tube((0, 0, 0), (0, 0, 0.40), 0.010, 8, 0.2), [lx(t) - c * 0.20 for t in np.linspace(0.05, 0.98, 43)], c), "W_Steel_Galv", OLD, 0.15)
    # Struts at the deck's level that hold the tower off the pier.
    pb = P(2.0, MG, TOP - depth(2.0) - 0.45)
    for s in (-1, 1): t = np.clip((pb[1] - gy - 0.1) / (head - gy), 0.1, 0.3); a_ = mid(s, t) - c * 0.20; e = np.array([pb[0], pb[1], pb[2]]) + c * 0.62 + b * (1, 0, 1) * (s * 0.45); d = unit(e - a_); laced(A, a_, e, 0.24, 0.24, UP, seed + 9 + s, 0.050, 0.007, WHITE, 0.26, 0.14); A.add(plate(rect(0.42, 0.42), 0.022, e + c * 0.008, h_, UP, 0.002, 0.012, 0.12), "W_Steel_Paint", WHITE, 0.2); A.bolts([e + c * 0.019 + h_ * x + UP * y for x in (-0.16, 0.16) for y in (-0.16, 0.16)], c, 0.024, "W_Steel_Galv", OLD, nut=True, bleed=0.8)

    # ---- winch and ropes ------------------------------------------------------------------------------------------------------------------------
    w0 = base + UP * (gy + 0.42); A.add(lathe([(0.0, -0.40), (0.30, -0.40), (0.30, -0.40), (0.30, -0.375), (0.30, -0.375), (0.19, -0.375)], 30).moved(w0, UP, np.cross(h_, UP), h_), "W_Steel_Paint", GREEN, 0.10); A.add(lathe([(0.19, 0.375), (0.30, 0.375), (0.30, 0.375), (0.30, 0.40), (0.30, 0.40), (0.0, 0.40)], 30).moved(w0, UP, np.cross(h_, UP), h_), "W_Steel_Paint", GREEN, 0.10)
    t = np.linspace(0, 24 * 2 * np.pi, 24 * 22); A.add(pipe(w0 + h_ * (-0.355 + 0.71 * t / t[-1])[:, None] + UP * (0.198 * np.cos(t))[:, None] + np.cross(h_, UP) * (0.198 * np.sin(t))[:, None], 0.0155, 7), "W_Steel_Galv", ROPE, 0.15); A.add(plate(rect(0.62, 0.52), 0.42, w0 + h_ * 0.88 - UP * 0.10, h_, UP, 0.03, 0.012, 0.1), "W_Steel_Paint", GREEN, 0.08); A.add(lathe([(0.0, -0.30), (0.14, -0.30), (0.17, -0.26), (0.17, 0.26), (0.14, 0.30), (0.0, 0.30)], 28).moved(w0 + h_ * 1.50 - UP * 0.06, UP, np.cross(h_, UP), h_), "W_Steel_Paint", GREEN, 0.06); A.add(tube(w0 - h_ * 0.60, w0 + h_ * 0.62, 0.035, 14, 0.2, True), "W_Steel_Paint", (0.24, 0.22, 0.20), 0.3)
    for x in (-0.52, 0.50, 1.50): A.add(plate([(-0.10, 0), (0.10, 0), (0.05, 0.36), (-0.05, 0.36)] if x < 1 else rect(0.36, 0.20, 0, 0.10), 0.40, base + h_ * x + UP * gy, c, UP, 0.004, 0.012, 0.12) if x > 1 else plate([(-0.24, 0), (0.24, 0), (0.09, 0.42), (-0.09, 0.42)], 0.030, base + h_ * x + UP * gy, c, UP, 0.003, 0.012, 0.12), "W_Steel_Paint", GREEN, 0.12)

    def rope(p0, p1, r=0.016, sag=0.004, lay=6.0):
        """A greased wire rope: strands wound where the eye can come near, plain above."""
        LINES.append([*(p0 + ORIGIN).tolist(), *(p1 + ORIGIN).tolist(), float(sag * np.linalg.norm(p1 - p0)), r])
        L_ = np.linalg.norm(p1 - p0); f = lambda k: p0 + (p1 - p0) * k - UP * (4 * sag * L_ * k * (1 - k)); m = min(lay / L_, 1.0); A.add(rope_on(np.array([f(k) for k in np.linspace(0, m, int(m * L_ / 0.045))]), r), "W_Steel_Galv", ROPE, 0.12); A.add(pipe(np.array([f(k) for k in np.linspace(m, 1, 40)]), r * 0.95, 8), "W_Steel_Galv", ROPE, 0.12) if m < 1 else None

    def lug(q, lat, h, to, seed_=0):
        """An eye on the deck's edge with a socket and a turnbuckle; returns where the rope begins."""
        p = P(q, lat, h); d = unit(to - p); k = unit(d - c * d.dot(c)); A.add(plate([(-0.17, -0.20), (0.17, -0.20), (0.06, 0.10), (-0.06, 0.10)], 0.026, p, b, n, 0.003, 0.012), "W_Steel_Paint", GREEN, 0.18); A.bolts([p + c * 0.015], c, 0.045, "W_Steel_Paint", (0.24, 0.22, 0.20), bleed=0.7); A.rust([p - n * 0.1 + b * x for x in (-0.12, 0, 0.12)], 0.8, 0.04, 0.8); e = unit(np.cross(d, c)); v = lambda x: p + d * x
        for s in (-1, 1): A.add(beam(flat(0.05, 0.014), v(-0.03) + c * s * 0.026, v(0.17) + c * s * 0.026, step=0.1, xdir=e), "W_Steel_Galv", OLD, 0.25); A.add(beam(flat(0.030, 0.018), v(0.30) + c * s * 0.036, v(0.86) + c * s * 0.036, step=0.15, xdir=e), "W_Steel_Galv", OLD, 0.25)
        for a, e_, r in ((0.13, 0.46, 0.018), (0.68, 1.02, 0.018), (0.28, 0.35, 0.048), (0.81, 0.88, 0.048), (0.13, 0.17, 0.038)): A.add(tube(v(a), v(e_), r, 12, 0.1, True), "W_Steel_Galv", OLD, 0.25)
        A.add(lathe([(0.030, 0.0), (0.045, 0.02), (0.045, 0.06), (0.024, 0.22), (0.020, 0.24)], 14).moved(v(1.00), e, np.cross(d, e), d), "W_Steel_Galv", OLD, 0.25); return v(1.22)
    (sf, Rf), (sb, Rb) = sheave; to = sf - h_ * Rf; e = lug(0.55, 6.10, 0.10, to); d = unit(sf - e); perp = unit(np.cross(d, c)); perp = perp if perp.dot(h_) < 0 else -perp; rope(e, sf + perp * (Rf + 0.004)); a0 = math.atan2(perp.dot(UP), perp.dot(h_))
    e2 = lug(9.6, 6.10, 0.10, sb); d2 = unit(sb - e2); pp = unit(np.cross(d2, c)); pp = pp if pp.dot(h_) > 0 else -pp; rope(e2, sb + pp * (Rb + 0.004)); a1 = math.atan2(pp.dot(UP), pp.dot(h_)); a0 = a0 if a0 > 0 else a0 + 2 * math.pi
    arc = [sf + (h_ * math.cos(a) + UP * math.sin(a)) * (Rf + 0.004) for a in np.linspace(a0, math.pi / 2, 12)] + [sb + (h_ * math.cos(a) + UP * math.sin(a)) * (Rb + 0.004) for a in np.linspace(math.pi / 2, a1, 12)]; A.add(pipe(np.array(arc), 0.016, 8), "W_Steel_Galv", ROPE, 0.12)
    for q, hh, x in ((18.2, 0.10, 0.62), (LEN - 5.6, 0.12, 0.78)):
        t_ = HD + h_ * x - UP * 0.10; e = lug(q, 6.10 if q < HEEL else 6.02, hh if q < HEEL else 0.02, t_); rope(e, t_)
    A.add(pipe(np.array([w0 + UP * 0.10 - np.cross(h_, UP) * 0.19 + h_ * 0.1, HD - UP * 0.4 - h_ * 0.02]), 0.016, 8), "W_Steel_Galv", ROPE, 0.12)
    return A


if __name__ == "__main__":
    X, Z = np.meshgrid(np.linspace(-46, 46, 93), np.linspace(-46, 46, 93)); Y = _G(X + ORIGIN[0], Z + ORIGIN[2]); g = np.stack([X, Y, Z], -1).reshape(-1, 3); i = (np.arange(92)[:, None] * 93 + np.arange(92)).ravel(); occ = (g, np.concatenate([np.stack([i, i + 93, i + 1], 1), np.stack([i + 1, i + 93, i + 94], 1)]))
    if len(sys.argv) < 2 or "ropes" in sys.argv:
        for k, tag in enumerate(("Near", "Far")): leaf(tag, 11 + 6 * k)
        json.dump(LINES, open(os.path.join(OUT, "ropes_bridge.json"), "w"))
    for k, tag in enumerate(("Near", "Far")):
        if len(sys.argv) < 2 or tag.lower() in sys.argv[1:]: leaf(tag, 11 + 6 * k).finish(ground=occ, samples=24, ao=(0.22, 2.5), level=lambda x, z: _G(x + ORIGIN[0], z + ORIGIN[2]))
    print("origin", ORIGIN.tolist())
