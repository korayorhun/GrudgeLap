"""THE HUT: a roadside stand of 5 x 4 m, rubble walls with the last of an olive and brown camouflage on them, a mossy shingle roof whose gable carries the name board over a serving hatch.
The original's name reads from the back (-z) only; the gable with the board is therefore at -z in the file, the door and the bench at -x, the side towards the road."""
import math
import numpy as np
from buildings_lib import *
from buildings_parts import *
from buildings_things import *
from buildings_barn import barrel, leaning
from buildings_house import gable_roof, moss_tone, bench, chimney_top

OLIVE, BROWN = np.array([0.50, 0.58, 0.33]), np.array([0.68, 0.50, 0.34])


def camouflage(p, seed=31):
    """How much olive (first) and brown (second) paint is left at points p of the walls."""
    a = np.stack([p[:, 0] + 0.6 * p[:, 2], p[:, 1] * 1.25, p[:, 2] - 0.6 * p[:, 0]], -1); big = noise(a / 1.35, seed) + 0.35 * noise(a / 0.5, seed + 1); flake = noise(p / 0.16, seed + 2) + 0.7 * noise(p / 0.055, seed + 3); hold = smooth(-0.55, 0.10, flake + 0.25 * noise(p / 0.9, seed + 4)); return smooth(0.05, 0.16, big) * hold, smooth(-0.12, -0.24, big) * hold


def rubble(b, f, W, h, holes=(), size=(0.18, 0.46), courses=(0.12, 0.24), proud=0.03, top=None, k=2):
    """A wall of field stones, laid in rough courses between the openings, bigger squared ones at the corners; painted once, the paint scaling off; mortar behind."""
    rng = b.rng; C, S, T = [], [], []; y = -0.22
    while y < h - 0.04:
        hh = min(rng.uniform(*courses), h - y + 0.02); ym = y + hh / 2
        for a, c in spans(-0.02, W + 0.02, [(q[0] - 0.02, q[1] + 0.02) for q in holes if q[2] - 0.02 < ym < q[3] + 0.02]):
            x = a
            while c - x > 0.05:
                edge = x == a or c - x < 0.6; w = rng.uniform(*size) * rng.choice((0.55, 0.8, 1.0, 1.0, 1.3)); w = max(w, 0.30) if edge else w; w = c - x if c - x - w < 0.10 else w; z = proud - 0.115 + rng.normal(0, 0.020); t = STONES[rng.integers(len(STONES))] * rng.uniform(0.66, 1.08)
                if top is None or min(top(x), top(x + w)) > y + hh * 0.7:
                    if hh > 0.17 and w < 0.30 and rng.random() < 0.35: q = rng.uniform(0.4, 0.6) * hh; C += [(x + w / 2, y + q / 2, z), (x + w / 2, y + q + (hh - q) / 2, z + rng.normal(0, 0.01))]; S += [(w * 1.02, q * 1.03, 0.25), (w * rng.uniform(0.85, 1.0), (hh - q) * 1.05, 0.25)]; T += [t, STONES[rng.integers(len(STONES))] * rng.uniform(0.66, 1.08)]
                    else: C.append((x + w / 2, ym + rng.normal(0, 0.012), z)); S.append((w * 1.03, hh * rng.uniform(0.92, 1.12), rng.uniform(0.24, 0.31))); T.append(t)
                x += w * 0.985
        y += hh * 0.965
    C, S = np.array(C), np.array(S); p = stones(b, "Stone", f(C[:, 0], C[:, 1], C[:, 2]), S, f, k=k, uvm=1.1, tint=np.array(T), rough=0.20, boxy=0.62); ol, br = camouflage(p["pos"]); lum = p["col"].mean(1, keepdims=True); p["col"] = p["col"] * (1 - 0.85 * ol[:, None]) + 0.85 * ol[:, None] * OLIVE * (0.35 + 0.8 * lum); p["col"] = p["col"] * (1 - 0.8 * br[:, None]) + 0.8 * br[:, None] * BROWN * (0.35 + 0.8 * lum)
    tp = top if top is not None else h; panel(b, "Concrete", f, 0.0, W, -0.22, (lambda x: np.minimum(tp(x), h)) if top is not None else h, proud - 0.052, holes=holes, tint=(0.66, 0.61, 0.53), cell=0.10, bump=0.030, uvm=2.0)


def hut():
    b, glass = Build(1971), Build(1972); rng = b.rng; w, d, ye, yr = 4.0, 5.0, 2.72, 4.36; k = (yr - ye) / (d / 2); S = sides(w, d); hw, hd = w / 2, d / 2; wood = WOOD(); wh = WHITE(); green = (0.30, 0.44, 0.33)      # the ridge along x; the name gable at +x, the road side at -z; turned at the end
    hatch = (1.15, 3.05, 1.10, 2.18); door = (0.55, 1.45, 0.0, 2.04); win = (2.35, 3.25, 1.10, 1.95); holes = dict(right=[hatch], back=[door, win], front=[(1.5, 2.3, 1.25, 1.95)], left=[(2.05, 2.95, 1.2, 2.0)]); gable = lambda x: ye - 0.04 + np.minimum(np.asarray(x, float), d - np.asarray(x, float)) * k
    for nm, (f, W) in S.items():
        side = nm in ("right", "left"); rubble(b, f, W, 2.62 if side else ye - 0.10, holes[nm], top=gable if side else None, k=2 if nm in ("right", "back") else 1)
        for h in holes[nm]:                 # heavy frames in the stone
            z = -0.03; t = dict(share=dict(silver=3, grey=2), ns=5, wob=0.003, bevel=0.006); x0, x1, y0, y1 = h
            timbers(b, f(np.array([x0 + 0.045, x1 - 0.045]), y0, z), f(np.array([x0 + 0.045, x1 - 0.045]), y1, z), 0.09, 0.17, up=f.z, **t); timbers(b, f(x0 - 0.10, y1 + 0.055, z + 0.005)[None], f(x1 + 0.10, y1 + 0.055, z + 0.005)[None], 0.15, 0.19, up=f.z, **t)
            if y0 > 0.2: timbers(b, f(x0 - 0.05, y0 + 0.01, z + 0.035)[None], f(x1 + 0.05, y0 + 0.01, z + 0.035)[None], 0.24, 0.05, up=f.y, **t)
        if side: plank_wall(b, f, 0.02, W - 0.02, [(2.56, 4.6, -0.03)], lambda x: gable(x) + 0.02, wh, "BoardsWhite", wear=lambda x, y: 0 * x + 0.52, widths=(0.115, 0.125), battens=0.9, missing=0.012, broken=0.05, tint=lambda x, y: np.asarray(green), new=0.0, bare_at=0.95)
    # ---- the hatch: a counter board, the shutter propped up on two sticks, shelves in the dark
    f, W = S["right"]; x0, x1, y0, y1 = hatch; timbers(b, f(x0 - 0.18, y0 + 0.045, 0.16 + 0.150 * np.arange(2)), f(x1 + 0.18, y0 + 0.045, 0.16 + 0.150 * np.arange(2)), 0.146, 0.034, up=f.y, share=dict(silver=3, grey=1), ns=7, wob=0.003); [timbers(b, f(q, y0 - 0.30, 0.03)[None], f(q, y0 + 0.01, 0.34)[None], 0.055, 0.045, up=f.x, share=dict(silver=1, grey=1)) for q in (x0 + 0.05, x1 - 0.05)]
    a = 1.12; up = f.z * math.sin(a) - f.y * math.cos(a) * 0.35 + f.y * 0.12; up = norm(up); hgt = 0.98; n = 5; ww = (x1 - x0 + 0.10) / n; hx = x0 - 0.05 + (np.arange(n) + 0.5) * ww; o = f(hx, y1 + 0.02, 0.085); m = norm(np.cross(f.x, up)); m = m if m[1] > 0 else -m; timbers(b, o, o + up * hgt, ww - 0.006, 0.022, up=m, sheet=wh, wear=0.5, tint=green, mat="BoardsWhite", ns=6, wob=0.003); [timbers(b, f(x0 - 0.02, y1 + 0.02, 0.085)[None] + up * q - m * 0.024, f(x1 + 0.02, y1 + 0.02, 0.085)[None] + up * q - m * 0.024, 0.10, 0.024, up=m, sheet=wh, wear=0.55, tint=green, mat="BoardsWhite", ns=5) for q in (0.14, hgt - 0.14)]
    for q in (x0 + 0.04, x1 - 0.04): timbers(b, f(q, y0 + 0.07, 0.24)[None], (f(q, y1 + 0.02, 0.085) + up * (hgt - 0.16) - m * 0.036)[None], 0.032, 0.026, up=f.x, share=dict(silver=1), ns=3, wob=0.002)
    sign(b, f, "hut", W / 2 - 1.36, 2.70, 0.075, s=0.97, t=0.026, bow=0.008, turn=-0.006, back=(0.16, 0.14, 0.12)); sign(b, f, "eggs", 3.42, 1.52, 0.052, s=0.95, turn=0.03, bow=0.004)
    # ---- inside
    ins = np.array([0.40, 0.36, 0.28]); q = 0.27
    for nm, (F, W2) in S.items(): panel(b, "Flat", F, q, W2 - q, 0.05, 2.62, -q, holes=holes[nm], tint=ins, out=False, cell=0.8)
    X, Z = np.meshgrid(np.linspace(-hw + q, hw - q, 5), np.linspace(-hd + q, hd - q, 5)); grid(b, "WoodGrey", np.stack([X, 0 * X + 0.06, Z], -1), np.stack([0.645 + 0.04 * (X / hw), Z / 6], -1), (0.55, 0.48, 0.40), flip=True); grid(b, "WoodGrey", np.stack([X, 0 * X + 2.62, Z], -1), np.stack([0.645 + 0.04 * (X / hw), Z / 6], -1), (0.45, 0.40, 0.34))
    g = Frame((-hw + q, 0, hd - q - 0.2), (0, 0, -1), (0, 1, 0)); L = d - 2 * q - 0.4; P, D, T = [], [], []; pal = np.array([(0.60, 0.36, 0.06), (0.44, 0.09, 0.05), (0.55, 0.52, 0.42), (0.12, 0.24, 0.14), (0.62, 0.48, 0.16), (0.28, 0.16, 0.09)])
    for yy in (0.70, 1.12, 1.54, 1.94):
        box(b, "WoodGrey", g, L / 2, yy, 0.17, L, 0.03, 0.30, wood, 11); x = 0.1
        while x < L - 0.2: c = rng.uniform(0.08, 0.26); h = rng.uniform(0.10, 0.30); P.append((x + c / 2, yy + 0.016, 0.18)); D.append((c * 0.9, h, 0.18)); T.append(pal[rng.integers(6)] * rng.uniform(0.7, 1.15)); x += c + (0.15 if rng.random() < 0.2 else 0)
    crates(b, g, P, D, np.array(T), yaw=0.06); C = S["right"][0]; [slat_crate(b, Frame(C(x, 1.168, z), norm(C.x + a_ * C.z), C.y), sx_, sy_, sz_, slats=2) for x, z, a_, sx_, sy_, sz_ in ((1.45, 0.05, 0.08, 0.36, 0.16, 0.27), (1.88, 0.10, -0.10, 0.32, 0.14, 0.26), (2.72, 0.06, 0.05, 0.36, 0.20, 0.27))]; cans(b, C, [(2.22, 1.162, 0.14), (2.35, 1.162, 0.09), (2.30, 1.162, 0.22)], 0.045, 0.15, tints=((0.66, 0.44, 0.10), (0.60, 0.36, 0.07)))
    eg = rng.random((40, 2)); pp = C(1.31 + 0.28 * eg[:, 0], 1.275 + 0.02 * eg[:, 1], -0.05 + 0.20 * eg[:, 1]); stones(b, "Flat", pp, np.array([0.046, 0.046, 0.058]) * rng.uniform(0.9, 1.1, (40, 1)), Frame(O3[0], (1, 0, 0), (0, 0, -1)), k=2, rough=0.0, boxy=0.0, tint=np.array([(0.66, 0.60, 0.50), (0.56, 0.36, 0.22)])[rng.integers(2, size=40)])
    # ---- the side towards the road: plank door on strap hinges, a small window, a bench, a lamp
    f, W = S["back"]; dx0, dx1 = door[0] + 0.09, door[1] - 0.09; n = 5; ww = (dx1 - dx0) / n; timbers(b, f(dx0 + (np.arange(n) + 0.5) * ww, 0.08, -0.02), f(dx0 + (np.arange(n) + 0.5) * ww, 1.98, -0.02), ww - 0.005, 0.026, up=f.z, sheet=wh, wear=0.58, tint=green, mat="BoardsWhite", ns=7, wob=0.003); [timbers(b, f(p[0], p[1], 0.006)[None], f(p[2], p[3], 0.006)[None], 0.12, 0.024, up=f.z, sheet=wh, wear=0.62, tint=green, mat="BoardsWhite", ns=4) for p in ((dx0, 0.35, dx1, 0.35), (dx0, 1.68, dx1, 1.68), (dx0 + 0.06, 0.42, dx1 - 0.06, 1.61))]
    for yy in (0.35, 1.68): strap(b, Frame(f(0, 0, 0.018), f.x, f.y), dx0, yy, 0.52)
    lathe(b, "Steel", Frame(f(dx1 - 0.09, 1.02, 0.0), f.x, f.z), [(0.028, 0), (0.026, 0.005), (0.011, 0.012), (0.011, 0.03), (0.026, 0.045), (0.026, 0.06), (0, 0.066)], 14, tint=(0.10, 0.09, 0.08)); window(b, f, win[0] + 0.05, win[2] + 0.03, win[1] - win[0] - 0.10, win[3] - win[2] - 0.05, wh, glass=glass, kind="fixed", bars=(2, 2), wear=0.55, tint=green, curtain="half", cloth=(0.55, 0.22, 0.16), cased=False, depth=0.12, trim_z=0.0, proud=0.02)
    f2, _ = S["front"]; h = holes["front"][0]; window(b, f2, h[0] + 0.05, h[2] + 0.03, h[1] - h[0] - 0.1, h[3] - h[2] - 0.05, wh, glass=glass, kind="fixed", bars=(2, 2), wear=0.6, tint=green, curtain="none", cased=False, proud=0.02); f3, _ = S["left"]; h = holes["left"][0]; window(b, f3, h[0] + 0.05, h[2] + 0.03, h[1] - h[0] - 0.1, h[3] - h[2] - 0.05, wh, glass=glass, kind="fixed", bars=(2, 2), wear=0.6, tint=green, curtain="none", cased=False, proud=0.02, boarded=False)
    for i, z in enumerate((0.30, 0.62)): stones(b, "Stone", f(np.array([1.0 + 0.05 * i]), np.array([0.015 - 0.03 * i]), np.array([z + 0.05])), np.array([[0.95, 0.16, 0.42]]), f, k=3, rough=0.10, boxy=0.8, tint=(0.95, 0.90, 0.82))
    bench(b, Frame(f(2.85, 0.0, 0.09), f.x, f.y), 0.0, 0.03, L=1.5, wear=0.7, tint=(0.55, 0.62, 0.50)); gooseneck(b, f, 1.0, 2.28, reach=0.42, r=0.16, rise=0.16, tint=(0.16, 0.24, 0.19))
    # ---- the roof under its moss, a stove pipe
    tone = moss_tone(1971, shade_front=0.55, amount=1.0, base=(0.95, 0.95, 0.92)); gable_roof(b, w, d, ye + 0.05, yr + 0.05, 0.42, 0.42, "cedar", tone, seed=1971, tails=True, missing=0.012, rake=(green, 0.55), patches=[(1, 0.6, 1.7, 0.5, 1.5, "tin")])
    pf = Frame((-0.75, 3.35, 0.95), (1, 0, 0), (0, 1, 0)); lathe(b, "Iron", pf, [(0.17, -0.10), (0.11, 0.30), (0.078, 0.33), (0.076, 1.35)], 20, uvm=5.44, dent=0.004, tint=(0.55, 0.42, 0.34)); lathe(b, "Iron", pf, [(0.15, 1.42), (0.15, 1.44), (0.02, 1.53), (0, 1.53)], 20, uvm=5.44, tint=(0.5, 0.36, 0.28)); [tube(b, "Flat", [pf(0.075 * math.cos(q), 1.32, 0.075 * math.sin(q)), pf(0.11 * math.cos(q), 1.43, 0.11 * math.sin(q))], 0.005, 5, tint=RUST) for q in (0.3, 2.4, 4.5)]
    # ---- the ground: trodden earth, flat stones, a barrel, crates, weeds
    skirt(b, w, d, (0.5, 1.7), 0.06, seed=4); litter(b, w, d, 180, reach=1.2); f, W = S["right"]; r = S["back"][0]; [slat_crate(b, Frame(f(x, y, z), norm(f.x + a_ * f.z), norm(f.y + t_ * f.z)), sx_, sy_, sz_) for x, y, z, a_, t_, sx_, sy_, sz_ in ((0.36, 0.05, 0.42, 0.10, 0.0, 0.52, 0.30, 0.36), (0.42, 0.355, 0.44, -0.16, 0.02, 0.50, 0.28, 0.34), (4.36, 0.06, 0.45, -0.22, 0.03, 0.50, 0.30, 0.38))]; barrel(b, Frame(r(3.72, 0.03, 0.44), norm(V(1, 0, 0.4)), (0, 1, 0)), rust=0.7); leaning(b, S["left"][0], 0.7, 3)
    fl = [(3.0, 0.4, 0.55, 0.42), (3.55, -0.1, 0.48, 0.5), (2.95, -0.75, 0.6, 0.4), (3.5, 0.9, 0.42, 0.42), (-0.55, -3.25, 0.55, 0.42), (-0.2, -3.75, 0.5, 0.46), (-0.75, -4.2, 0.46, 0.5)]; stones(b, "Stone", np.array([(x, 0.005, z) for x, z, _, _ in fl]), np.array([(a_, 0.10, c_) for _, _, a_, c_ in fl]), Frame(O3[0], (1, 0, 0), (0, 1, 0)), k=3, rough=0.10, boxy=0.75, tint=(0.92, 0.88, 0.80)); P = along_wall(rng, w, d, 90, 0.03, "fblr", clump=0.9); P = P[~((P[:, 0] > 1.9) & (np.abs(P[:, 2]) < 1.1)) & ~((P[:, 2] < -2.4) & (P[:, 0] > 0.3))]; tufts(b, P, h=rng.uniform(0.14, 0.48, len(P)), n=18, spread=0.07, dry=0.35)
    ground_dirt(b, mats=("Stone", "BoardsWhite", "WoodGrey"), amount=0.55, height=0.40); sag = 0.07

    def settle(p): q = p.copy(); x, y, z = p.T; t = np.clip(x / hw, -1.2, 1.2); q[:, 1] -= sag * (1 - np.minimum(t * t, 1.3)) * smooth(ye, yr, y); q[:, 1] += 0.02 * noise(np.stack([x / 1.7, z / 1.9], -1), 93) * smooth(1.5, 3.0, y); q[:, 2] += 0.012 * y * (np.abs(z) < 3.4); return q
    b.warp(settle); glass.warp(settle)
    for q in b.parts + glass.parts: q["pos"], q["nrm"] = (np.stack([v[:, 2], v[:, 1], -v[:, 0]], -1) for v in (q["pos"], q["nrm"]))          # a quarter turn: the name gable from +x to -z, the door from -z to -x
    return b, glass, dict(name="hut", replaces="Hut-THE HUT (174.7, 501.0): original position and yaw; the name reads at -z, the door side (-x) looks to the road")


O3 = ((0, 0, 0), (1, 0, 0), (0, 1, 0))
