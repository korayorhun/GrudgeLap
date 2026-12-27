"""The species of the package "woody": how each grows (woody_core.grow) and what its shoots, leaves and bark are like."""
import math, os
import numpy as np
import woody_core as wc
from woody_core import params, Skeleton, Plant, Occlusion, Bark, stations, around, unit, spline, thin_out, twigs, tube, leaves, noise3
from woody_palette import row_v, table

HOME = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "Import", "World", "Woody"))
MATERIAL = {"bark_sage": "W_Woody_BarkSage", "bark_cottonwood": "W_Woody_BarkCottonwood", "bark_aspen": "W_Woody_BarkAspen", "bark_willow": "W_Woody_BarkWillow", "deadwood": "W_Woody_Deadwood"}
PICTURE = {"bark_willow": "bark_cottonwood"}; TINT = {"bark_willow": (0.50, 0.42, 0.33)}      # a bark that borrows another one's pictures, and its tint


def relief(name, zones=((0.0, 1.0),), soft=9.0):
    """Height picture of a bark for the shape itself: blurred to what the mesh grid can carry, every repeating zone within itself.
    zones: shares from the foot (lower edge) up; the first and the last repeat, one between them happens once."""
    from PIL import Image
    a = np.asarray(Image.open(os.path.join(HOME, "_src", f"relief_{name}.png")).convert("L"), float) / 255; h = len(a); part = [a[int(round(h * (1 - z1))):int(round(h * (1 - z0)))] for z0, z1 in zones]; out = a.copy()
    def blur(b, sigma):
        k = np.exp(-2 * np.pi ** 2 * sigma ** 2 * (np.fft.fftfreq(b.shape[0])[:, None] ** 2 + np.fft.rfftfreq(b.shape[1])[None] ** 2)); return np.fft.irfft2(np.fft.rfft2(b) * k, s=b.shape)
    for i, (z0, z1) in enumerate(zones):
        if len(part[i]) == 0: continue
        if 0 < i < len(zones) - 1: b = blur(np.concatenate([part[i + 1], part[i], part[i - 1] if len(part[i - 1]) else part[i][-1:].repeat(64, 0)]), soft)[len(part[i + 1]):][:len(part[i])]
        else: b = blur(part[i], soft)
        out[int(round(h * (1 - z1))):int(round(h * (1 - z0)))] = b
    return out.astype(np.float32)


BARKS = {     # metres of one turn of the picture, metres of its height, zones as shares from the foot up (see woody_textures.py)
    "sage": lambda: Bark("bark_sage", 0.13, 0.13),
    "sage_old": lambda: Bark("deadwood", 0.14, 0.56),      # the shredded grey trunk of an old bush, and what is left of a dead one
    "cottonwood": lambda: Bark("bark_cottonwood", 0.55, 2.20, (0.0, 0.5), (0.5, 0.75), (0.75, 1.0), switch=0.13, relief=relief("cottonwood", ((0.0, 0.5), (0.5, 0.75), (0.75, 1.0))), depth=0.045),
    "aspen": lambda: Bark("bark_aspen", 0.80, 3.20, (0.0, 0.0), (0.0, 0.25), (0.25, 1.0), relief=relief("aspen", ((0.0, 0.0), (0.0, 0.25), (0.25, 1.0))), depth=0.02),
    "willow": lambda: Bark("bark_willow", 0.55, 2.20, (0.0, 0.5), (0.5, 0.75), (0.75, 1.0)),      # the smooth limb bark of the cottonwood, tinted by its material
    "dead": lambda: Bark("deadwood", 0.50, 2.00, relief=relief("deadwood"), depth=0.03),
}


def branch_sides(r):
    return int(np.clip(round(5 + 90 * r ** 0.75), 5, 40))


def wood(plant, sk, bark, twig_row, dead_row, rng, thick, tone, bark_tint, sides=branch_sides, lobes=0.05, smooth=lambda r: np.clip(6 * r, 0.004, 0.2), tol=0.25, base=None, start_rough=lambda order, r: False, relief=0.0, flare=0.45, twist=0.0, slack=0.0002, ends=lambda r: True, hidden=None):
    """Turns the skeleton into skins: what is thicker than `thick` gets bark, the rest goes to the leaf slot as twigs.
    tone(sk, nodes) -> palette place of twigs; bark_tint: palette row the bark is tinted with; hidden(points) -> whether a twig is left out, because nobody sees it."""
    L, R, T, S, V = [], [], [], [], []
    for par, c in sk.axes():
        nodes = c if par < 0 else np.concatenate([[par], c]); P = sk.pos[nodes]; r = sk.rad[nodes].copy()
        if par >= 0: r[0] = min(sk.rad[par], sk.rad[c[0]] * 1.05)
        if len(nodes) < 2: continue
        live = sk.alive[c[-1]]; big = r > (thick(P[:, 2]) if callable(thick) else thick); k = len(nodes) if big.all() else int(np.argmin(big))   # points 0..k-1 carry bark
        if k >= 2:
            j = min(k + 1, len(nodes)); Q, q, t = spline(P[:j], r[:j], smooth); par_r = sk.rad[par] if par >= 0 else 0.0
            if par >= 0 and flare > 0:      # a branch swells where it leaves its parent
                s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(Q, axis=0), axis=1))]); q = q * (1 + flare * np.exp(-np.maximum(s - par_r, 0) / (1.4 * q[0] + 0.3 * par_r + 1e-4)))
            if par >= 0: q = np.minimum(q, par_r * (0.88 + 0.9 * np.maximum(s / par_r - 0.9, 0)))      # its open end stays hidden inside the parent
            fl = base if par < 0 else None
            tube(plant.wood, Q, q, bark, rng, sides, row_v(bark_tint), rng.random(), tint_u=np.interp(t, np.arange(j), tone(sk, nodes[:j])), start_rough=start_rough(sk.order[c[0]], r[min(1, k - 1)]), lobes=lobes, relief=relief, flare=fl, cap=ends(r[j - 1]) if j == len(nodes) else False, first=par_r, twist=twist)
            nodes, P, r = nodes[k - 1:], P[k - 1:], r[k - 1:]
            if j == len(nodes) + k - 1 and len(nodes) < 2: continue
        if len(nodes) < 2 or (hidden is not None and r[0] < 0.006 and hidden(P)): continue
        i = thin_out(P, r, tol * float(np.median(r)) + slack); L.append(P[i]); R.append(r[i]); T.append(tone(sk, nodes[i]) * (1.0 if live else 0.35)); S.append(4 if r[0] > (0.010 if callable(thick) else 0.8 * thick) else 3); V.append(row_v(twig_row if live else dead_row))
    twigs(plant.leaf, L, R, T, S, V, rng)


def extend(sk, tips, length, rng, up=0.5, wob=0.1, pieces=4, droop=0.0):
    """Adds this summer's shoot to the given tips: a few nodes more, turning upwards (or hanging)."""
    m = len(tips); n = sk.n; k = pieces; N = n + m * k; sk.tips = n + np.arange(m) * k + k - 1; sk.grown = np.repeat(tips, k); names = "pos dir u len par cont lat order born died rad term light fall spur alive removed".split()
    old = {a: getattr(sk, a) for a in names}
    for a in names: v = old[a]; z = np.zeros((N,) + v.shape[1:], v.dtype); z[:n] = v; setattr(sk, a, z)
    i = n + np.arange(m)[:, None] * k + np.arange(k)[None]; sk.par[i] = i - 1; sk.par[i[:, 0]] = tips; sk.cont[i] = i + 1; sk.cont[i[:, -1]] = -1; sk.lat[i] = -1; sk.cont[tips] = i[:, 0]; sk.term[tips] = False; sk.term[i[:, -1]] = True; sk.alive[i] = True; sk.died[i] = 32000; sk.born[i] = sk.years
    d = sk.dir[tips].copy(); p = sk.pos[tips].copy(); L = np.broadcast_to(length, (m,)) / k; r0 = sk.rad[tips]
    for j in range(k):
        d = unit(d + np.array([0, 0, up / k * 2 - droop * (j + 1) / k]) + wob * rng.standard_normal((m, 3))); p = p + d * L[:, None]; q = i[:, j]; sk.pos[q] = p; sk.dir[q] = d; sk.len[q] = L; sk.order[q] = sk.order[tips]; sk.light[q] = sk.light[tips]; sk.rad[q] = r0 * (1 - 0.6 * (j + 1) / k)
    sk.n = N; return sk


def prune(sk, height, keep, rng):
    """Takes away side branches that never rise above `height` metres, one number or one a node (browsed, broken, shaded out); keep: share that stays."""
    top = sk.pos[:, 2].copy(); height = np.broadcast_to(height, sk.n)
    for i in range(sk.n - 1, 0, -1):
        if sk.par[i] >= 0: top[sk.par[i]] = max(top[sk.par[i]], top[i])
    for i in range(sk.n):
        j = sk.par[i]
        if j >= 0 and (sk.removed[j] or (sk.lat[j] == i and top[i] < height[i] and rng.random() > keep)): sk.removed[i] = True
    return sk


def unbroom(sk, share, thick, rng):
    """A crown grown from the light alone stands on a broom of bare parallel stems. Takes away this share of the side branches whose foot is `thick` metres (from, to) in radius, with all they
    carry: the leaves that can be paid for then stand closer together on fewer branches."""
    for i in range(sk.n):
        j = sk.par[i]
        if j >= 0 and (sk.removed[j] or (sk.lat[j] == i and thick[0] < sk.rad[i] < thick[1] and rng.random() < share)): sk.removed[i] = True
    return sk


# ----------------------------------------------------------------------------------------------------------- big sagebrush

def sagebrush(seed, height, width, stems=9, years=14, stalks=0.10, tone=0.30, dens=1.0, lead=0.85, thin=1.0, candle=(0.065, 0.185), shell=0.42, big=1.0, dead=None, arms=None, bare=0.0, broken=0.0, shape=None, bark="sage", **own):
    """Artemisia tridentata. Many crooked stems from one foot, bare inside, a shell of upright leafy shoots outside, in clumps.
    dead: (heading, share of the half width): what lies farther that way than this share has died and stands there without leaves; below -2 all of it; heading None: pockets of dead wood in the crown.
    What makes an old bush: arms: headings its stems lean to, the parts of a split foot with gaps between them; bare: the share of the height below which hardly a side branch is left; broken: the share of
    the middling branches that are gone with all they bore; shape: (heading, stretch along it, lean that way in heights, unevenness of the top), the wind's and the snow's work on it. bark: a row of BARKS."""
    rng = np.random.default_rng(seed); roots = []; az = rng.random() * 6.283; w = width / 2; steep = math.degrees(math.atan2(w, height))
    for i in range(stems):
        a = az + 2 * math.pi * (i + 0.5 * rng.random()) / stems; q = (i * 0.618 + 0.3) % 1.0; inc = math.radians(np.clip((0.25 + 1.55 * q) * steep + rng.normal(0, 4), 6, 80)); r = rng.uniform(0.01, 0.05) * (0.5 + width)
        if arms: a = arms[i % len(arms)] + rng.normal(0, 0.22); inc = math.radians(np.clip((0.55 + 0.75 * q) * steep + rng.normal(0, 5), 14, 78))
        roots.append(((r * math.cos(a), r * math.sin(a), -0.04), (math.sin(inc) * math.cos(a), math.sin(inc) * math.sin(a), math.cos(inc)), rng.uniform(0.6, 1.35)))
    g = dict(L0=0.030 * (0.55 + 0.5 * height), alpha=3.9, lam0=0.50, lam1=0.50, nlead=5, nlat=4, ang=46, angv=14, xi=0.24, eta0=0.03, eta1=0.07, noise0=0.24, noise1=0.20, hmax=height * 0.84, hpow=4, widthlim=w * 0.92, lump=0.18, lumpk=0.55 * width, lumpz=0.08,
             kext=1.0, h=0.05, shed=0.05, minq=0.28, grace=3, pbud=0.66, acro=1.0, sag=0.04, leafarea=0.0024 * thin, gexp=2.3, r0=0.0010, south=0.15, sky_low=1.0, vigsd=0.2, pdie=0.2, spurs=99); g.update(own); P = params(**g)
    ext = ((-w * 1.6, w * 1.6), (-w * 1.6, w * 1.6), (-0.1, height * 1.35)); ev = [(int(years * rng.uniform(0.45, 0.9)), rng.uniform(0.04, 0.16), 1) for _ in range(rng.integers(2, 5))]
    sk = Skeleton(P, seed, roots, years, ext, cap=120000, events=ev); sk.weather(seed, 7, fine=6); sk.rescale_radii(0.010 + 0.018 * height, tip=0.0011)
    if bare: prune(sk, bare * height * (0.6 + 0.8 * noise3(sk.pos * (1, 1, 0), 0.4 * width, seed + 9) ** 2), 0.08, rng)
    if broken: unbroom(sk, broken, (0.0016, 0.0050), rng)
    if shape:
        q = sk.pos; h = np.maximum(q[:, 2], 0.0); c, s = math.cos(shape[0]), math.sin(shape[0]); along = q[:, 0] * c + q[:, 1] * s
        top = 1.0 + shape[3] * np.clip(1.5 * noise3(q * (1, 1, 0), 0.42 * width, seed + 11), -1, 0.8); far = (shape[1] - 1) * along * np.clip(h / (0.25 * height), 0, 1) + shape[2] * h ** 1.4 / height ** 0.4
        sk.pos = np.stack([q[:, 0] + far * c, q[:, 1] + far * s, np.where(q[:, 2] > 0, q[:, 2] * top, q[:, 2])], 1)
        far = np.flatnonzero(sk.par >= 0); sk.dir[far] = unit(sk.pos[far] - sk.pos[sk.par[far]])
    p = Plant("sagebrush", BARKS[bark]()); br = noise3(sk.pos, 0.18, seed + 1); live = np.nonzero(sk.term & sk.alive & ~sk.removed)[0]
    # part of the tips carry this summer's upright shoot, which makes the outline spiky
    li = sk.light[live]; go = (rng.random(len(live)) < lead * np.clip((li - 0.25) / 0.35, 0, 1.3)); sk = extend(sk, live[go], rng.uniform(*candle, go.sum()) * (0.55 + 0.55 * height), rng, up=1.15, wob=0.06, pieces=3)
    br = np.concatenate([br, np.zeros(sk.n - len(br))]); own = np.arange(sk.n); own[sk.n - len(sk.grown):] = sk.grown; br = br[own]; light = sk.light[own]
    if dead:
        if dead[0] is None: gone = (noise3(sk.pos, 0.42 * width, seed + 5) > dead[1]) & (sk.rad < 0.0042)
        else: gone = sk.pos[:, 0] * math.cos(dead[0]) + sk.pos[:, 1] * math.sin(dead[0]) + 0.12 * width * noise3(sk.pos, 0.35 * width, seed + 5) > dead[1] * w
        bare = np.random.default_rng(seed + 6).random(sk.n) < np.where(sk.rad < 0.0015, 0.12, 0.01)     # the finest twigs have broken away here and there
        for i in range(sk.n):          # parents come before their branches
            j = sk.par[i]
            if j >= 0 and gone[j]: gone[i] = True
            if gone[i] and (bare[i] or (j >= 0 and sk.removed[j])): sk.removed[i] = True
        sk.alive[gone] = False
    def tn(s, n): return np.clip(0.95 - 90 * (s.rad[n] - 0.0011), 0.05, 0.95)
    wood(p, sk, p.bark, "sage_twig", "dead_twig", rng, 0.0055, tn, "sage_twig", lobes=0.16, smooth=lambda r: np.clip(3 * r, 0.012, 0.035), twist=1.2, tol=0.9, slack=0.0016)
    if dead:      # Twigs are thin closed tubes, which the mesh's simplifier drops a few metres off; strokes along them keep the dead side there, as its leaves keep the green one. Bleached wood is the
        # palest thing in the bush: silver-grey, never closed. Strokes and twigs let some light by, for the lit rims of real twigs, which no mesh this coarse has: without it the dead side was a black lump
        # against the sun, beside leaves that shine.
        for tint, colour in zip(p.leaf.W, p.leaf.C): colour[np.abs(tint[:, 1] - row_v("dead_twig")) < 1e-6, 2] = 0.12
        r7 = np.random.default_rng(seed + 7); k = np.nonzero(gone & ~sk.removed & (sk.rad < 0.0032) & (sk.par >= 0))[0]; k = k[r7.random(len(k)) < 0.67]; e = sk.pos[k] - sk.pos[sk.par[k]]
        leaves(p.leaf, "lance2", sk.pos[sk.par[k]], unit(e), around(unit(e), r7.random(len(k)) * 6.283), np.linalg.norm(e, axis=1) * 1.7, 1.4 * sk.rad[k] + 0.0008, np.clip(r7.normal(0.16, 0.12, len(k)), 0.01, 0.6), row_v("dead_twig"), r7.random(len(k)), thin=0.12)
    live = np.nonzero(sk.term & sk.alive & ~sk.removed)[0]; q = np.clip(light[live] / 0.32, 0.35, 1.1); long = np.isin(live, sk.tips); Lf = np.where(long, 1.0, rng.uniform(0.035, 0.070, len(live)) * q); sp = rng.uniform(0.0050, 0.0064, len(live)) * np.where(long, 0.80, 1.0) / dens
    S, D, dist, A, T = stations(sk, live, Lf, sp, seed, ages=np.where(long, 0, 6)); n = len(S)
    ts = np.clip(dist / 0.014, 0.40, 1.0) * np.where(long[T], 0.62 + 0.36 * np.clip(dist / 0.09, 0, 1), 1 - 0.25 * np.clip((dist - 0.04) / 0.05, 0, 1)); warm = tone + 0.10 * br[live][T] + 0.05 * rng.standard_normal(len(live))[T]
    B, DD, NN, LL, WW, TT, SEEN = [], [], [], [], [], [], []
    for k in range(3):       # a tuft: one long leaf and one or two short ones from its axil
        m = rng.random(n) < np.where(long[T], (1.0, 0.75, 0.40)[k], (1.0, 0.85, 0.50)[k]); i = np.nonzero(m)[0]; a = A[i] + (0, 0.55, -0.6)[k] + 0.25 * rng.standard_normal(len(i)); o = around(D[i], a)
        inc = np.radians(np.clip((7 + np.where(long[T[i]], 13, 27) * np.clip(dist[i] / 0.03, 0, 1)) + (0, 8, 12)[k] + 7 * rng.standard_normal(len(i)), 3, 80)); d = D[i] * np.cos(inc)[:, None] + o * np.sin(inc)[:, None]; d[:, 2] += 0.12; d = unit(d)
        SEEN.append(light[live][T[i]] - 0.10 * (k > 0) - 0.9 * np.clip(dist[i] - 0.05, 0, 0.1)); B.append(S[i] + o * 0.0009); DD.append(d); NN.append(unit(D[i] - d * (D[i] * d).sum(1, keepdims=True) + 0.25 * rng.standard_normal((len(i), 3)))); le = ts[i] * rng.uniform(0.018, 0.030, len(i)) * (1, 0.72, 0.58)[k] * big
        LL.append(le); WW.append(le * rng.uniform(0.17, 0.25, len(i)) + 0.0007); t = warm[T[i]] + 0.09 * rng.standard_normal(len(i)) - 0.10 * (dist[i] < 0.012); dry = rng.random(len(i)) < 0.010 + 0.05 * np.clip((dist[i] - 0.05) / 0.03, 0, 1) * ~long[T[i]]; TT.append(np.where(dry, rng.uniform(0.93, 1.0, len(i)), np.clip(t, 0.01, 0.86)))
    B, DD, NN, LL, WW, TT = (np.concatenate(x) for x in (B, DD, NN, LL, WW, TT)); N = len(B)
    out = np.concatenate(SEEN) > shell; rn, be, tw = rng.random(N), rng.normal(-0.10, 0.14, N), rng.normal(0, 0.35, N)      # leaves of the outer shell are folded, those in its shade plain wedges
    # As much leaf as with kites and single triangles, from as many triangles: inside, every second leaf stands for two.
    for k, long_, broad in ((out, 0.93, 0.84), (~out & (np.arange(N) % 2 == 0), 1.15, 1.26)): leaves(p.leaf, "tooth", B[k], DD[k], NN[k], LL[k] * long_, WW[k] * broad, TT[k], row_v("sage_leaf"), rn[k], bend=be[k], fold=0.45, round_=0.2, twist=tw[k], thin=0.16)
    # last year's flower stalks
    pick = live[(rng.random(len(live)) < stalks) & (light[live] > 0.35) & ~long]; stalk(p, sk, pick, rng, height)
    occ = Occlusion(np.concatenate([B + DD * LL[:, None] * 0.5, sk.pos[~sk.removed]]), np.concatenate([0.55 * LL * WW, np.full((~sk.removed).sum(), 6e-5)]), 0.03, k=0.8)
    p.sk = sk; p.info = dict(leaves=N, shoots=len(live)); return p.finish(occ)


def stalk(p, sk, tips, rng, height):
    L, R, T, S = [], [], [], []; BB, DD, LL, TT = [], [], [], []
    for i in tips:
        h = rng.uniform(0.09, 0.27) * (0.6 + 0.4 * height); n = 5; d = unit(sk.dir[i] * 0.5 + np.array([0, 0, 1.0]) + 0.16 * rng.standard_normal(3)); P = [sk.pos[i] - sk.dir[i] * 0.01]
        for _ in range(n): d = unit(d + 0.07 * rng.standard_normal(3) + np.array([0, 0, 0.05])); P.append(P[-1] + d * h / n)
        P = np.array(P); L.append(P); R.append(np.linspace(0.0011, 0.0005, n + 1)); T.append(np.linspace(0.45, 0.05, n + 1)); S.append(3); w = rng.random()
        for f in np.arange(0.38, 1.0, 0.016 / h * (1.5 if w < 0.5 else 0.9)):      # short side stalks with what is left of the heads
            if rng.random() < 0.25: continue
            b = np.array([np.interp(f * n, np.arange(n + 1), P[:, c]) for c in range(3)]); a = around(d[None], np.array([rng.random() * 6.283]))[0]; e = unit(d * 0.9 + a * 0.6); l = rng.uniform(0.008, 0.030) * (1.25 - f)
            L.append(np.array([b, b + e * l])); R.append(np.array([0.0004, 0.0004])); T.append(np.array([0.3, 0.5])); S.append(3)
            for _ in range(rng.integers(1, 4)): BB.append(b + e * l * rng.uniform(0.5, 1)); DD.append(unit(e + 0.7 * rng.standard_normal(3))); LL.append(rng.uniform(0.0025, 0.0045)); TT.append(rng.uniform(0.35, 0.95))
    twigs(p.leaf, L, R, T, S, row_v("sage_stalk"), rng)
    if BB: BB, DD = np.array(BB), np.array(DD); LL = np.array(LL); leaves(p.leaf, "lance2", BB, DD, around(DD, rng.random(len(BB)) * 6.283), LL, LL * 0.6, np.array(TT), row_v("sage_stalk"), rng.random(len(BB)), thin=0.3)


# ------------------------------------------------------------------------------------------------------- canes: rabbitbrush

def canes(P, D, length, rng, n=5, up=0.3, wob=0.08):
    """Slim shoots as lines of n + 1 points: feet P, first directions D; up: how strongly they turn upwards on the way."""
    m = len(P); d = unit(np.asarray(D, float)); X = np.empty((m, n + 1, 3)); X[:, 0] = P; L = np.broadcast_to(length, (m,))[:, None] / n
    for k in range(n): d = unit(d + np.array([0, 0, up / n]) + wob * rng.standard_normal((m, 3))); X[:, k + 1] = X[:, k] + d * L
    return X


def on(X, i, t):
    """Point and direction at the share t of line i."""
    n = X.shape[1] - 1; q = np.clip(t, 0, 0.9999) * n; k = q.astype(int); f = (q - k)[:, None]; a = X[i, k]; b = X[i, k + 1]
    return a * (1 - f) + b * f, unit(b - a)


def rabbitbrush(seed, height, width, stems=14, tone=0.45, fresh=1.0, heads=0.40):
    """Ericameria nauseosa in late June: pale felted canes of last year like a broom, dry flower heads of last autumn on many of them,
    this summer's grey to yellow green shoots with linear leaves rising between; no flowers before August."""
    rng = np.random.default_rng(seed); w = width / 2; roots = []; a0 = rng.random() * 6.283; steep = math.degrees(math.atan2(w * 0.85, height))
    for i in range(stems):
        a = a0 + 2.39996 * i + rng.normal(0, 0.3); inc = math.radians(np.clip(steep * 1.45 * math.sqrt((i + 0.6) / stems) + rng.normal(0, 5), 3, 68)); r = 0.075 * math.sqrt((i + 0.5) / stems) * (0.6 + width)
        roots.append(((r * math.cos(a), r * math.sin(a), -0.03), (math.sin(inc) * math.cos(a), math.sin(inc) * math.sin(a), math.cos(inc)), rng.uniform(0.7, 1.3)))
    P = params(L0=0.036 * height / 0.7, alpha=3.0, lam0=0.55, lam1=0.5, nlead=4, nlat=3, ang=36, angv=10, xi=0.10, eta0=0.10, eta1=0.14, noise0=0.10, noise1=0.12, hmax=height * 0.34, hpow=3, widthlim=w * 0.6, lump=0.15, lumpk=0.5 * width,
               kext=0.9, h=0.05, shed=0.05, minq=0.20, grace=3, pbud=0.55, acro=1.4, sag=0.03, leafarea=0.0022, gexp=2.3, r0=0.0014, south=0.1, sky_low=0.8, vigsd=0.2, pdie=0.2)
    sk = Skeleton(P, seed, roots, 7, ((-w * 1.6, w * 1.6), (-w * 1.6, w * 1.6), (-0.1, height * 1.35)), cap=60000); sk.weather(seed, 6, fine=5); sk.rescale_radii(0.006 + 0.007 * height, tip=0.0014)
    p = Plant("rabbitbrush", BARKS["sage"]()); row = row_v("rabbit_stem")
    wood(p, sk, p.bark, "rabbit_stem", "dead_twig", rng, 0.0042, lambda s, n: np.clip(0.42 - 60 * (s.rad[n] - 0.0014), 0.02, 0.45), "sage_twig", lobes=0.10, smooth=lambda r: np.clip(3 * r, 0.012, 0.04), tol=0.9)
    # last year's canes, one to three from every living tip
    live = np.nonzero(sk.term & sk.alive & ~sk.removed)[0]; j = np.repeat(live, rng.choice([1, 2, 3, 4], len(live), p=(0.15, 0.30, 0.35, 0.20))); m = len(j); out = sk.pos[j] * np.array([1, 1, 0]); out = out / (w + 1e-6)
    d = unit(sk.dir[j] + np.array([0, 0, 0.55]) + 0.35 * out + 0.24 * rng.standard_normal((m, 3))); room = height * (1.0 - 0.25 * (out ** 2).sum(1)) - sk.pos[j, 2]; L = np.clip(room * rng.uniform(0.55, 0.98, m), 0.06, 0.6)
    C = canes(sk.pos[j], d, L, rng, 6, 0.35, 0.07); dry = rng.random(m) < heads; r0 = 0.0011 + 0.0016 * L
    t = np.where(dry, rng.uniform(0.18, 0.40, m), rng.uniform(0.35, 0.72, m))
    twigs(p.leaf, list(C), [r0[i] * np.linspace(1, 0.55, 7) for i in range(m)], [np.clip(t[i] + np.linspace(-0.12, 0.12, 7), 0, 1) for i in range(m)], np.full(m, 4), row, rng)
    # what is left of last autumn's flower heads: a flat bunch of small brooms of straw-coloured bracts
    i = np.repeat(np.nonzero(dry)[0], rng.integers(5, 12, dry.sum())); a, e = on(C, i, 1 - 0.20 * rng.random(len(i)) ** 1.5); q = unit(e + 0.75 * around(e, rng.random(len(i)) * 6.283) * rng.uniform(0.3, 1, (len(i), 1)) + [0, 0, 0.25]); l = rng.uniform(0.012, 0.045, len(i)); h = a + q * l[:, None]
    twigs(p.leaf, list(np.stack([a, h], 1)), [np.array([0.0006, 0.0005])] * len(i), [np.array([0.2, 0.3])] * len(i), np.full(len(i), 3), row, rng)
    k = np.repeat(np.arange(len(i)), 6); n = len(k); b = unit(q[k] + 0.62 * around(q[k], np.tile(np.arange(6), len(i)) * 1.047 + rng.normal(0, 0.3, n)) * rng.uniform(0.35, 1.1, (n, 1))); le = rng.uniform(0.007, 0.013, n)
    leaves(p.leaf, "lance2", h[k] - q[k] * 0.002, b, unit(q[k] + 0.3 * rng.standard_normal((n, 3))), le, le * 0.24 + 0.0006, np.clip(rng.normal(0.25, 0.18, len(i))[k] + rng.normal(0, 0.1, n), 0, 1), row_v("rabbit_head"), rng.random(n), bend=rng.normal(0.15, 0.2, n), thin=0.45)
    # this summer's shoots from the upper part of the canes, leaves all along
    i = np.repeat(np.arange(m), rng.poisson(np.where(dry, 3.2, 2.6) * fresh)); n = len(i); f = np.where(dry[i], rng.uniform(0.15, 0.72, n), rng.uniform(0.30, 1.0, n)); a, e = on(C, i, f); s = unit(e + 0.55 * around(e, rng.random(n) * 6.283) + [0, 0, 0.45]); ls = np.clip(rng.normal(0.115, 0.040, n), 0.04, 0.21) * (0.55 + 0.6 * height)
    S = canes(a, s, ls, rng, 4, 0.35, 0.06); g = np.clip(rng.normal(0.80, 0.10, n), 0.5, 1); twigs(p.leaf, list(S), [np.linspace(0.0010, 0.0005, 5)] * n, [np.clip(x + np.linspace(-0.15, 0.1, 5), 0, 1) for x in g], np.full(n, 3), row, rng)
    c = np.maximum(3, (ls / 0.0052).astype(int)); i = np.repeat(np.arange(n), c); u = np.concatenate([(np.arange(x) + 0.5) / x for x in c]); z = np.concatenate([np.arange(x) for x in c]); a, e = on(S, i, u); N = len(i); o = around(e, z * 2.4 + i * 1.7 + rng.normal(0, 0.3, N))
    inc = np.radians(np.clip(52 - 30 * u + rng.normal(0, 9, N), 8, 80)); b = e * np.cos(inc)[:, None] + o * np.sin(inc)[:, None]; le = rng.uniform(0.026, 0.050, N) * (0.62 + 0.75 * np.sin(np.pi * np.clip(0.12 + 0.72 * u, 0, 1))) * (0.7 + 0.45 * height)
    tn = np.clip(tone + 0.22 * (rng.normal(0, 1, n)[i] * 0.5 + (u - 0.5) * 0.6) + 0.06 * rng.standard_normal(N), 0.01, 0.92); tn = np.where(rng.random(N) < 0.012 + 0.05 * (u < 0.15), rng.uniform(0.94, 1, N), tn)
    leaves(p.leaf, "linear", a, b, unit(e - b * (e * b).sum(1, keepdims=True) + 0.3 * rng.standard_normal((N, 3))), le, rng.uniform(0.0015, 0.0025, N), tn, row_v("rabbit_leaf"), rng.random(N), bend=rng.normal(-0.10, 0.16, N), fold=0.4, twist=rng.normal(0, 0.5, N), thin=0.45)
    occ = Occlusion(np.concatenate([a, C.reshape(-1, 3), sk.pos[~sk.removed]]), np.concatenate([0.7 * le * 0.002, np.full(m * 7, 2.0e-4), np.full((~sk.removed).sum(), 6e-5)]), 0.03, k=0.9)
    p.sk = sk; p.info = dict(leaves=N, canes=m, shoots=n); return p.finish(occ)


# ----------------------------------------------------------------------------------------------------------------- willow

def willow(seed, height, width, stems=30, years=7, tone=0.40, leaf=0.052, **own):
    """Salix, the clumps along the ditches: a fountain of slim stems from one stool, leaves on the upper two thirds, feathery top."""
    rng = np.random.default_rng(seed); w = width / 2; roots = []; a0 = rng.random() * 6.283; steep = math.degrees(math.atan2(w * 0.62, height))
    for i in range(stems):
        q = math.sqrt((i + 0.4) / stems); a = a0 + 2.39996 * i + rng.normal(0, 0.25); inc = math.radians(np.clip(steep * 1.5 * q + rng.normal(0, 5), 1, 58)); r = 0.17 * width * q * rng.uniform(0.7, 1.2)
        roots.append(((r * math.cos(a), r * math.sin(a), -0.08), (math.sin(inc) * math.cos(a), math.sin(inc) * math.sin(a), math.cos(inc)), rng.uniform(0.45, 1.5)))
    g = dict(L0=0.072 * (0.45 + 0.2 * height), alpha=5.5, lam0=0.68, lam1=0.55, nlead=10, nlat=7, ang=36, angv=9, xi=0.10, eta0=0.07, eta1=0.13, noise0=0.055, noise1=0.09, hmax=height * 0.92, hpow=4, widthlim=w * 0.95, lump=0.28, lumpk=0.5 * width,
             kext=0.65, h=0.14, shed=0.03, minq=0.11, grace=3, pbud=0.62, acro=0.9, sag=0.10, leafarea=0.0050, gexp=2.1, r0=0.0011, south=0.2, sky_low=0.9, vigsd=0.25, pdie=0.1, spurs=99); g.update(own); P = params(**g); R = w * 1.7
    sk = Skeleton(P, seed, roots, years, ((-R, R), (-R, R), (-0.15, height * 1.35)), cap=200000, events=[(int(years * 0.7), 0.05, 1), (int(years * 0.85), 0.03, 1)]); sk.weather(seed, 4, fine=2.0); sk.rescale_radii(0.0055 + 0.0042 * height, tip=0.0011); p = Plant("willow", BARKS["willow"]())
    def tn(s, n): return np.clip(1.0 - 0.62 * (s.rad[n] - 0.0011) / 0.0045, 0.05, 1.0)
    wood(p, sk, p.bark, "willow_stem", "dead_twig", rng, 0.0058, tn, "willow_stem", lobes=0.04, smooth=lambda r: np.clip(7 * r, 0.05, 0.15), sides=lambda r: int(np.clip(round(4 + 70 * r ** 0.75), 5, 9)), tol=0.9, slack=0.002, flare=0.3)
    c, a = broadleaf(p, sk, seed, rng, leafy=0.24, spacing=0.0135, size=leaf, aspect=0.27, stalk=0.007, inc=40, droop=0.05, shape="lance", row="willow_leaf", tone=tone, noise_size=0.7, thin=0.7, bend=0.10, short=(0.06, 0.0080), lo=0.6, stalk_w=0.0010, spur=(0.60, 3.5), dry=0.004, face=0.25, far="lance2", split=1.9)
    occ = Occlusion(np.concatenate([c, sk.pos[~sk.removed]]), np.concatenate([a, 2 * sk.rad[~sk.removed] * sk.len[~sk.removed]]), 0.10, k=0.6); p.sk = sk; return p.finish(occ)


# ------------------------------------------------------------------------------------------------------------------ aspen

def neighbours(rng, n, near, far, height, crown=1.5, base=0.45, dens=0.55, gap=None, time=11):
    """Crowns of the trees around, for a tree that grows in a grove; gap: direction (radians) with nobody in it."""
    out = []; a0 = rng.random() * 6.283
    for i in range(n):
        a = a0 + 6.283 * (i + rng.uniform(-0.3, 0.3)) / n
        if gap is not None and math.cos(a - gap) > 0.35: continue
        d = rng.uniform(near, far); out.append((d * math.cos(a), d * math.sin(a), crown * rng.uniform(0.8, 1.2), height * rng.uniform(0.85, 1.12), base * rng.uniform(0.7, 1.1), dens, time))
    return out


def broadleaf(p, sk, seed, rng, leafy, spacing, size, aspect, stalk, inc, droop, shape, row, tone, noise_size, thin, per=1.0, bend=0.12, fold=0.3, dry=0.002, hang=0.6, face=0.35, lo=0.25, round_=0.35, stalk_w=0.0013, short=(0.030, 0.0065), far=None, split=1e9, spur=(0.0, 4.0), most=None, lowest=-9.0, clumps=None, vary=0.17, stalked=True, fine=None, string=0.004):
    """Leaves on stalks along the youngest shoots of a tree. inc: degrees between stalk and shoot; droop: how far the blade turns down;
    face: how much the blades turn their upper side to the light; short: length and leaf spacing of the short shoots, old tips that put out
    only a cluster of leaves every year; spur: share of the sleeping side buds on two- to six-year-old wood that carry a cluster, and
    leaves in it, string metres apart (set closer than a finger's breadth they are a star); most: how many leaves can be paid for: of more, those are left out that are hardly seen from beside the tree;
    clumps(places): how likely a leaf is to stand there, 0 to 1, where they stand in bunches; fine: (z0, z1, share): below z0 metres, where the
    crash replay's camera stands among them, the leaves are that much smaller and as many more as cover the same, above z1 all as big as `size`; `most` then counts leaves of the shape `far`.
    Returns the leaf places for the occlusion."""
    live = np.nonzero(sk.term & sk.alive & ~sk.removed)[0]; q = np.clip(sk.light[live] / 0.30, lo, 1.1); m = len(live); young = sk.years - 1 - sk.born[live] < 1
    S, D, dist, A, T = stations(sk, live, np.where(young, leafy * rng.uniform(0.6, 1.35, m), short[0] * rng.uniform(0.7, 1.3, m)) * q, np.where(young, spacing, short[1]) / q ** 0.35 * rng.uniform(0.85, 1.2, m), seed, ages=np.where(young, 1, 99))
    k = rng.random(len(S)) < per; S, D, dist, A = S[k], D[k], dist[k], A[k]
    if spur[0] > 0:
        near = sk.light.copy()          # only buds were measured: the wood between them gets the light of the next one outwards
        for i in range(sk.n - 1, -1, -1):
            if near[i] == 0 and sk.cont[i] >= 0: near[i] = 0.92 * near[sk.cont[i]]
        j = np.nonzero((near > 0.08) & (sk.lat < 0) & ~sk.term & sk.alive & ~sk.removed & (sk.par >= 0) & (sk.rad < 0.02))[0]; age = sk.years - 1 - sk.born[j]; j = j[(age >= 1) & (age <= 6) & (rng.random(len(j)) < spur[0])]
        c = rng.poisson(spur[1] * np.clip(near[j] / 0.30, lo, 1.1)); j = np.repeat(j, c); o1 = np.concatenate([np.arange(x) for x in c]) if len(c) else np.zeros(0); e = around(sk.dir[j], sk.pos[j, 0] * 97 + sk.pos[j, 2] * 61); d1 = unit(e + 0.5 * sk.dir[j])
        S = np.concatenate([S, sk.pos[j] + e * sk.rad[j][:, None] + d1 * (string * o1)[:, None]]); D = np.concatenate([D, d1]); dist = np.concatenate([dist, np.full(len(j), 0.03)]); A = np.concatenate([A, o1 * 2.4 + sk.pos[j, 1] * 53])
    k = S[:, 2] > lowest; S, D, dist, A = S[k], D[k], dist[k], A[k]
    def small(X): return 1 - (1 - fine[2]) * np.clip((fine[1] - X[:, 2]) / (fine[1] - fine[0]), 0, 1) if fine else np.ones(len(X))
    if fine:
        j = np.nonzero(rng.random(len(S)) < 1 / small(S) ** 2 - 1)[0]; S = np.concatenate([S, S[j] + D[j] * rng.uniform(-0.012, 0.012, (len(j), 1))]); D, dist, A = np.concatenate([D, D[j]]), np.concatenate([dist, dist[j]]), np.concatenate([A, A[j] + rng.uniform(1.0, 5.3, len(j))])
    if most and len(S) > most:
        seen = Occlusion(S, 0.62 * size * size * aspect * 0.8, 0.30, k=0.55, to=Occlusion.EYES).at(S); w = np.clip(seen / 0.35, 0.06, 1.0) * (clumps(S) if clumps else 1.0); low, high = 0.0, 1e3
        cost = np.where(S[:, 2] < split, len(wc.SHAPES[shape][1]) / len(wc.SHAPES[far][1]), 1.0) if fine else 1.0      # what is paid for is triangles
        for _ in range(40): share = 0.5 * (low + high); low, high = (share, high) if (np.minimum(share * w, 1) * cost).sum() < most else (low, share)
        k = rng.random(len(S)) < np.minimum(share * w, 1); S, D, dist, A = S[k], D[k], dist[k], A[k]
    n = len(S); o = around(D, A); g = np.radians(np.clip(rng.normal(inc, 14, n) - 22 * (dist < 0.02), 8, 105)); d = unit(D * np.cos(g)[:, None] + o * np.sin(g)[:, None]); ls = stalk * rng.uniform(0.65, 1.25, n)
    e = unit(d + np.array([0, 0, -0.35]) * rng.uniform(0, 1, (n, 1))); foot = S + 0.5 * ls[:, None] * (d + e); b = unit(e + np.array([0, 0, -1.0]) * droop * rng.uniform(0.3, 1.5, (n, 1)) + 0.30 * rng.standard_normal((n, 3)))
    light = np.array([0.0, -0.25, 1.0]); N = unit(light * face + rng.standard_normal((n, 3)) * (1 - face) * hang + D * 0.1); L = size * np.clip(rng.normal(1, vary, n), 0.5, 1.4) * np.clip(0.62 + dist / 0.05 * 0.38, 0.62, 1.0) * small(S)
    t = tone + 0.13 * noise3(S, noise_size, seed + 3) + 0.10 * noise3(S, noise_size * 0.25, seed + 4) + 0.11 * rng.standard_normal(n) + 0.12 * (dist < 0.03); t = np.where(rng.random(n) < dry, rng.uniform(0.95, 1.0, n), np.clip(t, 0.01, 0.92))
    W = L * aspect * rng.uniform(0.88, 1.12, n); rn = rng.random(n); be = rng.normal(bend, 0.12, n); fo = fold * rng.uniform(0.3, 1.5, n); tw = rng.normal(0, 0.25, n); low = S[:, 2] < split
    for sh, k in ((shape, low), (far or shape, ~low)):       # above `split` metres nobody can stand beside the leaves: the simpler shape does
        if k.any(): leaves(p.leaf, sh, foot[k], b[k], N[k], L[k], W[k], t[k], row_v(row), rn[k], stalk=S[k] if k is low and stalked else None, bend=be[k], fold=fo[k], round_=round_, twist=tw[k], thin=thin, stalk_w=stalk_w)
    p.info = dict(leaves=n, shoots=m); return foot + b * L[:, None] * 0.5, 0.62 * L * L * aspect


def tiers(rng, height, width, foot, boughs, ragged=0.35, lead=0.50, size=1.0):
    """An aspen's crown as its boughs make it: each rises steeply from the stem, bends over and carries leaves along its outer half in masses of its own, higher than they are wide, which hang from it and
    overlap those of the bough below; between them one sees the stem, the sky or the shade. foot: height of the lowest leaves as a share of the tree's; ragged: how unevenly far the boughs reach;
    lead: half width in metres of the leading shoot's own leaves; size: of the masses. Returns them for woody_core.grow."""
    top, low = 0.95 * height, foot * height; out = []; a = rng.random() * 6.283
    for i in range(boughs):
        t = (i + rng.uniform(-0.3, 1.3)) / boughs; t = min(max(t, 0.0), 1.0); a += 2.4 + rng.normal(0, 0.6); z = low + 0.6 + (top - 0.8 - low) * t
        reach = 0.5 * width * float(np.interp(t, (0.0, 0.15, 0.40, 0.70, 0.90, 1.0), (0.55, 0.82, 1.0, 0.92, 0.66, 0.40))) * (1 + ragged * rng.uniform(-1.0, 0.7)); rise = rng.uniform(0.55, 1.15) + 0.45 * t; bend = rng.normal(0, 0.45)
        for s in (0.34, 0.62, 0.86, 1.0):
            b = a + bend * (s - 0.3); r = size * (0.25 + 0.11 * reach) * math.exp(rng.normal(0, 0.24)) * (0.85 if s < 0.4 else 1.0); h = r * rng.uniform(1.05, 1.90); d = s * reach - 0.5 * r * (s > 0.9); q = z - rise * reach * (1 - s) ** 1.3 - 0.35 * h * (s > 0.5) + rng.normal(0, 0.12)
            out.append((d * math.cos(b), d * math.sin(b), q, r, h))
            if s > 0.5 and rng.random() < 0.70:
                g = rng.choice((-1, 1)) * rng.uniform(0.45, 0.95) * (0.4 + 0.25 * reach); r *= rng.uniform(0.60, 1.0); out.append((d * math.cos(b) - g * math.sin(b), d * math.sin(b) + g * math.cos(b), q + rng.uniform(-0.55, 0.45), r, r * rng.uniform(1.0, 1.8)))
    for t in np.linspace(0.40, 1.0, 6): out.append((rng.normal(0, 0.10), rng.normal(0, 0.10), low + (top - low) * t, lead * (1.5 - 1.0 * t) * rng.uniform(0.8, 1.2), 0.8))
    return np.array(out)


def aspen(seed, height, width, base, years=None, lean=(0.0, 0.0), grove=5, gap=None, tone=0.42, dead=6, crook=0.05, leaf=0.052, hurt=2, near=(2.2, 3.8), ntime=16, ndens=0.15, nbase=0.45, stand=2.3, start=True, short=(0.034, 0.0056), leafy=0.30, spur=(0.75, 5.0), most=None, split=3.6, far="kite", crown=None, plume=0.12, hang=0.45, bunch=0.55, gaps=0.50, bald=None, **own):
    """Populus tremuloides in a grove: one slim pale trunk, the shaded lower branches dead or gone. stand: how closed the grove round it is: at 2.3 only a tuft high up is left, at 0.5 the crown
    of a grove's edge hangs down to the flowers. The plan plants its groves so thinly (three and a half metres from tree to tree) that nearly every tree stands at an edge.
    most: leaves that can be paid for; split, far: above so many metres the leaves have the simpler shape: below them the crash replay's camera stands among them, and no aspen stands nearer
    than 17 m to a road; crown: how its boughs part the crown (tiers), without it the crown is one lobe; plume: share of the best lit shoots that stand out of the boughs' masses; hang: of the others,
    those that hang down from them; bunch, gaps: the leaves stand in bunches of so many metres, and so much of the room between them is empty; bald: (share of the height from which the
    leader is dead, share of the boughs that are), for the one tree in twenty that has begun to die: bare grey wood over what is still green."""
    rng = np.random.default_rng(seed); w = width / 2; years = years or int(12 + 1.6 * height); masses = tiers(np.random.default_rng(seed + 500), height, width, **crown) if crown else ()
    g = dict(L0=0.120, alpha=6.0, lam0=0.72, lam1=0.52, nlead=5, nlat=4, ang=56, angv=11, xi=0.16, eta0=0.30, eta1=0.10, noise0=crook, noise1=0.13, hmax=height * 0.90, hpow=5, widthlim=w * 0.85, lump=0.22, lumpk=1.1 * width,
             kext=0.62, h=0.30, shed=0.045, minq=0.08, grace=3, pbud=0.50, acro=1.3, sag=0.10, leafarea=0.013, gexp=2.0, r0=0.0016, south=0.25, sky_low=0.9, vigsd=0.25, pdie=0.12, spurs=99, stand=stand, standp=1.5, leanx=lean[0], leany=lean[1])
    if crown: g.update(free=1.0, hpow=3.5, hmax=0.93 * height, stand=0.1, lump=0.10, lumpz=0.28, lumpk=0.9, alpha=7.5, lam0=0.62, pbud=0.80)
    g.update(own); P = params(**g); tip = P[wc.R0]
    nb = neighbours(rng, grove, *near, height, dens=ndens, time=ntime, base=nbase, gap=gap) if grove else []; R = max(w * 2.2, 1.6); ev = [(int(years * rng.uniform(0.6, 0.95)), rng.uniform(0.03, 0.10), 1) for _ in range(hurt)]
    sk = Skeleton(P, seed, [((0, 0, -0.25), (lean[0] * 3 + rng.normal(0, 0.05), lean[1] * 3 + rng.normal(0, 0.05), 1), 1.0)], years, ((-R, R), (-R, R), (-0.3, height * 1.2)), cap=250000, neighbours=nb, events=ev, lobes=masses)
    if crown:      # the best lit shoots stand out of the outline, or the crown looks clipped
        j = np.nonzero(sk.term & sk.alive & (sk.light > 0.42))[0]; j = j[rng.random(len(j)) < plume]; extend(sk, j, rng.uniform(0.18, 0.55, len(j)), rng, up=0.9, wob=0.12, pieces=3)
        # What grows towards the light clothes a bough's upper side only, and every bough was an umbrella: shoots that hang from it close the room above the next one.
        j = np.nonzero(sk.term & sk.alive & (sk.light > 0.06) & (sk.born < sk.years))[0]; j = j[rng.random(len(j)) < hang]; extend(sk, j, rng.uniform(0.16, 0.58, len(j)), rng, up=-0.2, wob=0.18, pieces=3, droop=1.1)
    sk.weather(seed, dead, fine=1.3); sk.rescale_radii(base, tip=tip); p = Plant("aspen", BARKS["aspen"]())
    if bald:
        lost = np.zeros(sk.n, bool); short_lived = rng.random(sk.n) < 0.30
        for i in range(sk.n):
            j = sk.par[i]
            if j < 0: continue
            side = sk.lat[j] == i; lost[i] = lost[j] or (sk.order[i] == 0 and sk.pos[i, 2] > bald[0] * height) or (side and sk.order[i] == 1 and rng.random() < bald[1])
            if lost[i] and (sk.removed[j] or (side and sk.order[i] >= 2 and short_lived[i])): sk.removed[i] = True
        sk.alive[lost] = False
    def tn(s, n): return np.clip(1.0 - 0.7 * (s.rad[n] - tip) / 0.006, 0.0, 1.0)
    fl = rng.random(3) * 6.283; out = 1.0 if base > 0.04 else 0.5
    def flare(th, s, r): return 1 + out * np.exp(-np.maximum(s - 0.2, 0) / 0.22) * (0.30 + 0.16 * np.cos(3 * th + fl[0]) + 0.10 * np.cos(5 * th + fl[1]))
    def bunches(X):
        """1 inside a bunch of leaves, near 0 between two: bunches higher than wide, for the leaves hang from their shoots. Flat ones made a crown of pads, as if clipped."""
        v = noise3(X * (1.0, 1.0, 0.62), bunch, seed + 21) + 0.45 * noise3(X * (1.0, 1.0, 0.8), 0.42 * bunch, seed + 22); return 0.06 + 0.94 * np.clip((v - (gaps - 0.55) * 1.2 + 0.12) / 0.26, 0, 1)
    bare = min(1.0, 0.075 * most / max(1, (sk.term & sk.alive & ~sk.removed).sum())) if crown else 1.0
    def hidden(P): return rng.random() > bare * (0.10 + 0.90 * float(bunches(P[-1:])[0]))      # a crown of more shoots than its leaves can clothe shows fewer of them, or it stands in a brown haze
    wood(p, sk, p.bark, "aspen_twig", "dead_twig", rng, lambda z: np.where(z < 2.5, 0.0055, 0.011), tn, "aspen_twig", hidden=hidden if crown else None, lobes=0.035, smooth=lambda r: np.clip(4.5 * r, 0.05, 0.18), base=flare, start_rough=lambda o, r: start and o == 0, sides=lambda r: int(np.clip(round(4 + 95 * r ** 0.72), 5, 30)), tol=0.9, slack=0.020)
    c, a = broadleaf(p, sk, seed, rng, leafy=leafy, spacing=0.020, size=leaf, aspect=0.95, stalk=leaf * 0.85, inc=58, droop=0.75, shape="round", row="aspen_leaf", tone=tone, noise_size=1.2, thin=0.95, short=short, spur=spur, lo=0.4, far=far, split=split, most=most, **(dict(clumps=bunches, vary=0.24) if crown else {}))
    occ = Occlusion(np.concatenate([c, sk.pos[~sk.removed]]), np.concatenate([a, 2 * sk.rad[~sk.removed] * sk.len[~sk.removed]]), min(0.22, height * 0.04), k=0.6); p.sk = sk
    # A full crown shades itself in the game too: with the usual floor its shade was dark twice over, and the groves stood black in their meadow.
    return p.finish(occ, leaf_floor=0.40)


def aspen_sapling(seed, height, width, base, years, tone=0.55, lean=(0.0, 0.0), **own):
    """A root sucker beside the old trees: smooth stem, long leafy shoots, large leaves, nothing dead yet."""
    g = dict(L0=0.075, alpha=6.5, lam0=0.62, nlead=8, nlat=5, pbud=0.80, ang=48, eta0=0.35, eta1=0.14, noise0=0.045, h=0.12, leafarea=0.008, r0=0.0013, minq=0.10, sag=0.05, xi=0.12, kext=0.7); g.update(own)
    return aspen(seed, height, width, base, years=years, lean=lean, grove=0, tone=tone, leaf=0.058, hurt=0, stand=0.8, start=False, short=(0.045, 0.0075), leafy=0.26, spur=(0.3, 3.0), split=0.6, far="lance", **g)


# ------------------------------------------------------------------------------------------------------- narrowleaf cottonwood

def trunk_sides(r):
    """Corners of a thick stem: fine enough (3.4 cm) to carry the furrows of the bark in the shape itself."""
    return int(np.clip(round(2 * np.pi * r / 0.034), 20, 100)) if r > 0.16 else int(np.clip(round(3.6 + 56 * r ** 0.75), 5, 18))


def trunk_step(r): return 0.046 if r > 0.16 else float(np.clip(9 * r, 0.14, 0.5))


def plumes(rng, limbs, ragged=0.35, knots=4, bow=2.8, skirt=1.0):
    """A cottonwood's crown as its big limbs make it: each leaves the stem, spreads at once, stands up and carries a plume of its own; between two plumes the sky stands open.
    limbs: (direction in turns, metres from the stem at its top, height of its top, half width of its plume, height where it leaves the stem, height where its leaves begin).
    ragged: how unevenly a plume is made, or it looks clipped to a spindle; knots: rounded masses that stand out of its sides, each about a branch of the limb;
    bow: how soon a limb reaches its distance from the stem; skirt: the masses that hang from the outer limbs down to where the cattle browse, as shares of the plume's width.
    Without the last two, and with plumes that begin thin, the crown narrows downwards like a balloon on its string: a tree of an open pasture is widest in its lower half.
    Returns the masses for woody_core.grow and for each of them the number of its limb and its share of the way up."""
    fork = max(q[4] for q in limbs); out = [(0.0, 0.0, 0.5 * fork, 0.9, 0.5 * fork + 0.9)]; own = [(-1, 0.0)]
    for k, (turn, away, top, wide, start, foot) in enumerate(limbs):
        a = 6.283 * turn; n = max(6, int(round((top - start) / 1.1))); side = 0.0; a1 = rng.random() * 6.283
        for i in range(n):
            t = i / (n - 1); r = wide * float(np.interp(t, (0.0, 0.18, 0.45, 0.70, 0.88, 1.0), (0.85, 0.97, 1.0, 0.90, 0.72, 0.50))) * (1 + 0.5 * ragged * rng.uniform(-1, 1) * min(1, 3 * t)); h = max(1.2 * r, 0.75 * (top - start) / n)
            z = start + (top - h - start) * t; d = away * (1 - (1 - t) ** bow); side = 0.6 * side + ragged * wide * rng.normal(0, 0.5); x, y = d * math.cos(a) - side * math.sin(a), d * math.sin(a) + side * math.cos(a)
            out.append((x, y, max(z, 0.6 * h), r, h)); own.append((k, t))
        for i in range(knots):
            t = 0.28 + 0.62 * (i + rng.uniform(0.1, 0.9)) / knots; a1 += 2.4 + rng.normal(0, 0.4); r = wide * rng.uniform(0.45, 0.78) * (1.15 - 0.45 * t); d = away * (1 - (1 - t) ** bow); g = wide * rng.uniform(0.75, 1.15) * (1.1 - 0.35 * t); z = start + (top - start) * t
            out.append((d * math.cos(a) + g * math.cos(a1), d * math.sin(a) + g * math.sin(a1), max(z, 0.8 * r), r, r * rng.uniform(0.85, 1.25))); own.append((k, t))
        for i in range(2 if skirt and away > 1.2 else 0):
            b = a + rng.normal((-0.32, 0.32)[i], 0.12); r = skirt * wide * rng.uniform(0.62, 0.92); h = rng.uniform(1.15, 1.70); d = 0.80 * away + rng.uniform(0.25, 0.60) * wide
            out.append((d * math.cos(b), d * math.sin(b), foot + 0.80 * h, r, h)); own.append((k, 0.1))
        if skirt and away > 5.0:      # a limb that long has to be led out low, or no branch ever reaches the skirt at its end
            out.append((0.52 * away * math.cos(a), 0.52 * away * math.sin(a), foot + 1.15, 0.85 * wide, 1.35)); own.append((k, 0.1))
    return np.array(out), np.array(own)


def cottonwood(seed, limbs, base, most, stems=1, years=26, tone=0.42, leaf=0.118, spur=6.0, dead=5, hurt=((0.75, 0.05), (0.88, 0.03)), spread=0.5, splay=0.16, crook=0.10, lean=(0.0, 0.0), flare_=0.30, browse=2.2, plume=0.16, hang=0.14, lump=1.10, gaps=0.55, rim={}, broom=0.30, bald=(), **own):
    """Populus angustifolia in the open: thick furrowed trunk or several, big limbs with a plume each (plumes), pale wood between them; some dead tops.
    most: leaves; plume: share of the outermost shoots that stand up out of the outline; hang: of the others, those that hang; lump, gaps: the leaves stand in bunches of so many metres, and so much of the room between them is empty;
    broom: share of the bare stems inside that is taken out (unbroom); bald: (number of a limb, height in metres from which it is dead) ..., grey bare wood above the green; browse: side branches that never rise higher are gone, as far as cattle and elk reach."""
    rng = np.random.default_rng(seed); height = max(q[2] for q in limbs); w = max(q[1] + q[3] for q in limbs)
    g = dict(L0=0.185, alpha=3.4, lam0=0.55, lam1=0.52, nlead=5, nlat=4, ang=48, angv=13, xi=0.26, eta0=0.18, eta1=0.13, noise0=crook, noise1=0.14, hpow=5,
             kext=0.56, h=0.45, shed=0.040, minq=0.07, grace=4, pbud=0.76, acro=1.5, sag=0.12, leafarea=0.030, gexp=2.1, r0=0.0021, south=0.25, sky_low=2.6, vigsd=0.25, pdie=0.12, spurs=99, etalow=-0.30, zlow=4.5); g.update(own); P = params(**g)
    roots = []; a0 = rng.random() * 6.283
    for i in range(stems):
        a = a0 + 6.283 * (i + rng.uniform(-0.2, 0.2)) / stems; q = spread * rng.uniform(0.6, 1.1) if stems > 1 else 0.0; t = splay * rng.uniform(0.6, 1.4) if stems > 1 else 0.0
        roots.append(((q * math.cos(a), q * math.sin(a), -0.35), (lean[0] + t * math.cos(a), lean[1] + t * math.sin(a), 1), rng.uniform(0.75, 1.2) if stems > 1 else 1.0))
    masses, limb = plumes(rng, limbs, **rim); R = w + 3.0; sk = Skeleton(P, seed, roots, years, ((-R, R), (-R, R), (-0.4, height + 3.0)), cap=400000, events=[(int(years * y), q, 1) for y, q in hurt], lobes=masses)
    def nearest(X):
        """The mass each point belongs to."""
        out = np.empty(len(X), int)
        for k in range(0, len(X), 50000): x = X[k:k + 50000, None]; out[k:k + 50000] = (((x[..., 0] - masses[:, 0]) ** 2 + (x[..., 1] - masses[:, 1]) ** 2) / masses[:, 3] ** 2 + ((x[..., 2] - masses[:, 2]) / masses[:, 4]) ** 2).argmin(1)
        return out
    j = np.nonzero(sk.term & sk.alive & (sk.light > 0.42))[0]; j = j[rng.random(len(j)) < plume]; extend(sk, j, rng.uniform(0.30, 0.85, len(j)) * (0.6 + 0.4 * np.clip(sk.pos[j, 2] / height, 0, 1)), rng, up=1.1, wob=0.10, pieces=3)
    j = np.nonzero(sk.term & sk.alive & (sk.light > 0.06) & (sk.born < sk.years))[0]; j = j[rng.random(len(j)) < hang]; extend(sk, j, rng.uniform(0.20, 0.60, len(j)), rng, up=0.0, wob=0.14, pieces=3, droop=0.7)
    # Every limb's leaves begin at a height of its own, or the crown ends in a level line, as if clipped.
    foot = np.maximum(np.array([q[5] for q in limbs] + [browse]), browse)[limb[nearest(sk.pos), 0].astype(int)]
    sk.weather(seed, dead, fine=1.0); prune(sk, foot + 0.5 * noise3(sk.pos, 1.1, seed + 9), 0.0, rng); sk.rescale_radii(base, tip=0.0021); unbroom(sk, broom, (0.0045, 0.020), np.random.default_rng(seed + 900)); p = Plant("cottonwood", BARKS["cottonwood"]())
    if bald:
        own_limb = limb[nearest(sk.pos), 0]; gone = np.random.default_rng(seed + 901).random(sk.n) < 0.25; lost = np.zeros(sk.n, bool)
        for k, z in bald: lost |= (own_limb == k) & (sk.pos[:, 2] > z)
        for i in range(sk.n):
            j = sk.par[i]
            if j < 0: continue
            lost[i] |= lost[j]
            if lost[i] and (sk.removed[j] or (sk.lat[j] == i and gone[i])): sk.removed[i] = True
        sk.alive[lost] = False
    def tn(s, n): return np.clip(1.0 - 0.75 * (s.rad[n] - 0.0021) / 0.008, 0.0, 1.0)
    fl = rng.random(3) * 6.283
    def flare(th, s, r): return 1 + np.exp(-np.maximum(s - 0.35, 0) / 0.45) * (flare_ + 0.14 * np.cos(3 * th + fl[0]) + 0.10 * np.cos(5 * th + fl[1]) + 0.05 * np.cos(8 * th + fl[2]))
    def bunches(X):
        """1 inside a bunch of leaves, near 0 between two."""
        v = noise3(X * (1.0, 1.0, 0.75), lump, seed + 21) + 0.45 * noise3(X, 0.42 * lump, seed + 22); return 0.08 + 0.92 * np.clip((v - (gaps - 0.55) * 1.2 + 0.12) / 0.26, 0, 1)
    aspect = 0.37; live = np.nonzero(sk.term & sk.alive & ~sk.removed)[0]; dark = Occlusion(sk.pos[live], 1.5 * most * 0.62 * leaf * leaf * aspect * 0.8 / len(live), 0.40, k=0.55, to=Occlusion.EYES)
    bare = min(1.0, 0.12 * most / len(live))      # a crown of more shoots than its leaves can clothe shows fewer of them
    def hidden(P): return rng.random() > bare * np.clip(float(dark.at(P[-1:])[0]) / 0.30, 0.05, 1.0) * (0.08 + 0.92 * float(bunches(P[-1:])[0]))      # between two bunches of leaves only the limbs show, not a brown haze of twigs
    wood(p, sk, p.bark, "cottonwood_twig", "dead_twig", rng, lambda z: np.where(z < 3.0, 0.009, 0.022), tn, "cottonwood_twig", lobes=0.05, smooth=trunk_step, base=flare, start_rough=lambda o, r: r > 0.055, sides=trunk_sides, tol=0.9, relief=1.0, flare=0.40, slack=0.040, hidden=hidden)
    # The blades hang and show themselves to an eye on the ground, as a poplar's do.
    c, a = broadleaf(p, sk, seed, rng, leafy=0.46, spacing=0.017, size=leaf, aspect=aspect, stalk=leaf * 0.22, lo=0.70, inc=46, droop=0.72, face=0.26, shape="lance", far="lance2", split=3.2, stalked=True, fine=(3.0, 5.0, 0.60), string=0.013, row="cottonwood_leaf", tone=tone, noise_size=2.2, thin=0.85, bend=0.16, short=(0.120, 0.0100), stalk_w=0.0014, spur=(0.95, spur), most=most, lowest=0.5, clumps=bunches)
    occ = Occlusion(np.concatenate([c, sk.pos[~sk.removed]]), np.concatenate([a, 2 * sk.rad[~sk.removed] * sk.len[~sk.removed]]), 0.30, k=0.55); p.sk = sk; p.info["area"] = round(float(a.sum())); return p.finish(occ, leaf_floor=0.18)


# --------------------------------------------------------------------------------------------------------------- dead wood

def dead_sides(r): return int(np.clip(round(2 * np.pi * r / 0.020), 22, 110)) if r > 0.07 else int(np.clip(round(5 + 85 * r ** 0.75), 5, 22))


def dead_step(r): return 0.030 if r > 0.07 else float(np.clip(5 * r, 0.03, 0.2))


def snag(seed, height, width, base, years=20, broken=0.80):
    """A poplar dead for decades: bark and twigs gone, limbs broken short, the top torn off, silver-grey wood with drying cracks."""
    rng = np.random.default_rng(seed); w = width / 2
    P = params(L0=0.20, alpha=3.2, lam0=0.58, lam1=0.52, nlead=5, nlat=4, ang=52, angv=12, xi=0.22, eta0=0.20, eta1=0.08, noise0=0.09, noise1=0.16, hmax=height, hpow=5, widthlim=w * 0.8, lump=0.3, lumpk=0.4 * width, lumpz=0.2, oval=0.3,
               kext=0.8, h=0.45, shed=0.10, minq=0.16, grace=4, pbud=0.6, acro=1.5, sag=0.12, leafarea=0.03, gexp=2.1, r0=0.002, spurs=99)
    R = w * 1.7; sk = Skeleton(P, seed, [((0, 0, -0.35), (0.04, 0.02, 1), 1.0)], years, ((-R, R), (-R, R), (-0.4, height * 1.25)), cap=300000, events=[(int(years * 0.6), 0.08, 1), (int(years * 0.8), 0.06, 1)]); sk.weather(seed, 9, fine=1.5); sk.rescale_radii(base, tip=0.002)
    order = np.where(sk.par < 0, 0, sk.order); cut = rng.random(sk.n); top = height * broken
    for par, c in sk.axes():                                  # every limb has lost its end somewhere
        r = sk.rad[c]; stay = rng.uniform(0.30, 0.95) if par >= 0 else 2.0; k = np.nonzero((np.arange(len(c)) > stay * len(c)) | (r < 0.006 + 0.010 * rng.random()) | ((par < 0) & (sk.pos[c, 2] > top)))[0]
        if len(k): sk.removed[c[k[0]:]] = True
    for i in range(sk.n):
        if sk.par[i] >= 0 and sk.removed[sk.par[i]]: sk.removed[i] = True
    sk.alive[:] = False; sk.died[:] = 0; p = Plant("snag", BARKS["dead"]()); fl = rng.random(3) * 6.283
    def flare(th, s, r): return 1 + np.exp(-np.maximum(s - 0.35, 0) / 0.40) * (0.26 + 0.16 * np.cos(3 * th + fl[0]) + 0.10 * np.cos(5 * th + fl[1]))
    wood(p, sk, p.bark, "dead_twig", "dead_twig", rng, 0.0075, lambda s, n: np.clip(0.15 + 0.3 * rng.random(len(n)), 0, 1), "dead_twig", lobes=0.07, smooth=dead_step, base=flare, sides=dead_sides, tol=0.8, relief=1.0, flare=0.35, twist=0.10, slack=0.002, ends=lambda r: "torn" if r > 0.014 else True)
    q = np.nonzero(~sk.removed)[0]; occ = Occlusion(sk.pos[q], 2 * sk.rad[q] * sk.len[q], 0.30, k=0.6); p.sk = sk; p.info = dict(limbs=len(p.wood.P)); return p.finish(occ)


def log(seed, length, r0, r1, stubs=6, bow=0.05, ends=("cut", "torn"), fork=False, sink=0.12, flare_=0.0):
    """A fallen trunk, bark long gone, lying along x, a little sunk in, with what is left of its branches."""
    rng = np.random.default_rng(seed); n = 24; t = np.linspace(0, 1, n); x = (t - 0.5) * length; R = r0 + (r1 - r0) * t ** 0.9; ph = rng.random(4) * 6.283
    y = bow * length * (np.sin(np.pi * t + 0.4 * ph[0] / 6.283) - 0.6) + 0.03 * np.sin(7 * t + ph[1]); z = R * (1 - 2 * sink) + 0.05 * length * bow * np.sin(np.pi * t) + 0.02 * np.sin(5 * t + ph[2]); X = np.stack([x, y, z], 1); p = Plant("log", BARKS["dead"]()); d = (X[0] - X[1]) / np.linalg.norm(X[0] - X[1])
    # the thick end faces -x: its own short piece turned round, so that both ends can be torn or cut
    fl = (lambda th, s, r: 1 + flare_ * np.exp(-s / 0.35) * (1 + 0.5 * np.cos(3 * th + ph[3]))) if flare_ else None
    m = n // 3; Q, q, _ = spline(X[m::-1], R[m::-1], dead_step); fl2 = (lambda th, s, r: 1 + flare_ * np.exp(-np.maximum(s[-1] - s, 0) / 0.30) * (1 + 0.5 * np.cos(3 * th + ph[3]))) if flare_ else None
    Q2, q2, _ = spline(X[m:], R[m:], dead_step); v = row_v("dead_twig"); up = np.array([0, 0, 1.0])
    # one skin from end to end; the thick end gets its cap by a second call that only makes the end
    A, a, _ = spline(X, R, dead_step); tube(p.wood, A, a, p.bark, rng, dead_sides, v, rng.random(), tint_u=np.full(len(A), 0.3), start_rough=False, lobes=0.07, relief=1.0, flare=(lambda th, s, r: fl(th, s, r)) if fl else None, cap=ends[1], seed_dir=up, twist=0.12)
    f = p.wood; k = dead_sides(r0); th = np.linspace(0, 2 * np.pi, k + 1); T = d; U = unit(up - T * T[2]); W = np.cross(T, U); D = np.cos(th)[:, None] * U + np.sin(th)[:, None] * W; first = f.P[0]; ang = np.arctan2((first[:, :] - X[0]) @ W, (first[:, :] - X[0]) @ U) % (2 * np.pi); s0 = np.abs((first - X[0]) @ T) < 0.012; o = np.argsort(ang[s0]); rad = np.linalg.norm((first - X[0]) - ((first - X[0]) @ T)[:, None] * T, axis=1)[s0][o]
    RR = np.interp(th, np.concatenate([ang[s0][o] - 2 * np.pi, ang[s0][o], ang[s0][o] + 2 * np.pi]), np.tile(rad, 3)); RR[-1] = RR[0]; wc.stem_end(f, ends[0], X[0], T, D, RR, th / 6.283 * max(1, round(2 * np.pi * r0 / p.bark.width)), p.bark.height, 0.3, v, rng.random(), rng, p.bark, 0.0)
    for i in range(stubs):
        q = rng.uniform(0.18, 0.93); c = np.array([np.interp(q, t, X[:, j]) for j in range(3)]); r = np.interp(q, t, R); a = rng.uniform(-0.2, np.pi + 0.2); e = unit(np.array([rng.uniform(0.2, 0.7), math.cos(a), max(math.sin(a), -0.05)])); br = r * rng.uniform(0.18, 0.40); L = r + rng.uniform(0.06, 0.55) * (1.4 if fork and i == 0 else 0.8)
        if fork and i == 0: br = r * 0.72; L = 1.5; e = unit(np.array([0.8, 0.55, 0.25]))
        K = np.array([c + e * L * u + np.array([0.10 * L, 0, 0.12 * L]) * u * u for u in np.linspace(0, 1, 5)]); G = np.linspace(br * 1.25, br * 0.8, 5); H, h, _ = spline(K, G, lambda r: 0.03); s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(H, axis=0), axis=1))])
        tube(p.wood, H, np.minimum(h * (1 + 0.5 * np.exp(-np.maximum(s - r, 0) / (1.2 * br))), r * (0.80 + 0.9 * np.maximum(s / r - 0.95, 0))), p.bark, rng, lambda r: max(10, dead_sides(r)), v, rng.random(), tint_u=np.full(len(H), 0.3), start_rough=False, lobes=0.05, relief=0.6, cap="torn", first=r, twist=0.3)
    c = np.concatenate([X + D0 * R[:, None] * 0.7 for D0 in (np.array([0, 1, 0]), np.array([0, -1, 0]), np.array([0, 0, 0.4]))]); occ = Occlusion(c, 0.02, 0.12, k=0.4); p.info = dict(stubs=stubs); p.sk = None; return p.finish(occ)


def stump(seed, height, radius, kind="cut", roots=5, lean=0.04, lobes=0.09):
    """What is left where a tree stood: weathered grey foot with root swellings, sawn, snapped or rotten hollow."""
    rng = np.random.default_rng(seed); p = Plant("stump", BARKS["dead"]()); v = row_v("dead_twig"); fl = rng.random(4) * 6.283; a0 = rng.random() * 6.283; X = np.array([[lean * z * 1.0, 0.3 * lean * z, z] for z in np.linspace(-0.25, height, 7)]); R = radius * np.linspace(1.12, 0.94, 7)
    ra = a0 + 2 * np.pi * (np.arange(roots) + rng.uniform(-0.25, 0.25, roots)) / roots; wd = rng.uniform(0.24, 0.36, roots); am = rng.uniform(0.55, 1.15, roots); up = np.array([1.0, 0, 0])
    def flare(th, s, r):
        g = np.zeros(np.broadcast_shapes(th.shape, s.shape))
        for a, w, h in zip(ra, wd, am): g = g + h * np.exp(-(((th - a + np.pi) % (2 * np.pi) - np.pi) / w) ** 2)
        return 1 + np.exp(-np.maximum(s - 0.20, 0) / (0.42 * radius + 0.05)) * (0.12 + g)
    A, a, _ = spline(X, R, dead_step); tube(p.wood, A, a, p.bark, rng, lambda r: 72 if kind != "rotten" else 84, v, rng.random(), tint_u=np.full(len(A), 0.3), start_rough=False, lobes=lobes, relief=1.0, flare=flare, cap=kind, seed_dir=up, twist=0.15)
    for a in ra:                  # roots that run out under the soil
        L = rng.uniform(1.2, 2.4) * radius + radius; e = np.array([math.cos(a), -math.sin(a), 0]) ; q = rng.normal(0, 0.25); K = []
        for u in np.linspace(0, 1, 7): d = np.array([math.cos(-a + q * u), math.sin(-a + q * u), 0]); K.append(d * (0.35 * radius + L * u) + np.array([0, 0, -0.10 * radius + 0.06 * radius * math.sin(4 * u + q * 9) - 0.35 * radius * u ** 1.4]))
        K = np.array(K); G = radius * np.linspace(0.40, 0.13, 7) * rng.uniform(0.75, 1.1); H, h, _ = spline(K, G, lambda r: 0.03); tube(p.wood, H, h, p.bark, rng, lambda r: max(9, dead_sides(r)), v, rng.random(), tint_u=np.full(len(H), 0.35), start_rough=False, lobes=0.10, relief=0.6, cap=True, first=0.6 * radius, twist=0.3)
    t = np.linspace(0, 2 * np.pi, 24, endpoint=False); c = np.concatenate([np.stack([radius * 0.8 * np.cos(t), radius * 0.8 * np.sin(t), np.full(24, z)], 1) for z in np.linspace(0, height * 0.9, 6)]); occ = Occlusion(c, 0.006, 0.08, k=0.4); p.info = dict(roots=roots); p.sk = None; return p.finish(occ)


SPECIES = {
    "sagebrush_a": lambda: sagebrush(11, 0.85, 1.35, stems=9, stalks=0.04, leafarea=0.0026, dens=1.08),
    "sagebrush_b": lambda: sagebrush(17, 1.00, 1.45, stems=8, stalks=0.09, tone=0.24, leafarea=0.0032, big=1.15, dens=1.08),
    "sagebrush_c": lambda: sagebrush(18, 0.76, 1.42, stems=11, stalks=0.02, tone=0.38, leafarea=0.0029, big=1.08),
    "sagebrush_d": lambda: sagebrush(13, 0.66, 1.20, stems=9, stalks=0.10, tone=0.28, leafarea=0.0025),
    "sagebrush_e": lambda: sagebrush(14, 0.50, 0.95, stems=8, stalks=0.04, tone=0.42, leafarea=0.0022),
    "sagebrush_f": lambda: sagebrush(15, 0.36, 0.70, stems=7, stalks=0.0, tone=0.33, leafarea=0.0020),
    "sagebrush_g": lambda: sagebrush(19, 0.90, 1.55, stems=11, stalks=0.05, tone=0.36, leafarea=0.0028, big=1.05, dead=(0.8, -0.12)),
    "sagebrush_h": lambda: sagebrush(20, 0.68, 1.30, stems=9, stalks=0.03, tone=0.46, leafarea=0.0024, dead=(3.9, -0.22)),
    # What age, snow and cattle make of it: sprawling, on bare legs, more dead than alive, dead, lopsided; and a seedling.
    "sagebrush_i": lambda: sagebrush(31, 0.60, 1.55, stems=13, stalks=0.03, tone=0.42, leafarea=0.0026, broken=0.12, dead=(None, 0.50), shape=(0.5, 1.45, 0.10, 0.45)),
    "sagebrush_j": lambda: sagebrush(32, 0.98, 1.25, stems=6, stalks=0.05, tone=0.22, leafarea=0.0030, big=1.1, arms=(0.4, 2.3, 4.2), bare=0.75, broken=0.24, dead=(None, 0.52), shape=(1.2, 1.15, 0.35, 0.35)),
    "sagebrush_k": lambda: sagebrush(44, 0.80, 1.45, stems=9, stalks=0.03, tone=0.48, leafarea=0.0026, arms=(0.2, 1.9, 3.6, 5.0), broken=0.12, dead=(2.2, 0.02), shape=(2.6, 1.2, 0.15, 0.40), bark="sage_old"),
    "sagebrush_l": lambda: sagebrush(34, 0.58, 1.20, stems=7, stalks=0.0, leafarea=0.0026, arms=(0.9, 2.6, 4.1, 5.7), broken=0.30, dead=(0.0, -9.0), shape=(0.3, 1.35, 0.15, 0.5), bark="sage_old"),
    "sagebrush_m": lambda: sagebrush(36, 0.70, 1.30, stems=10, stalks=0.08, tone=0.30, leafarea=0.0026, broken=0.10, dead=(None, 0.62), shape=(4.0, 1.25, 0.25, 0.55)),
    "sagebrush_n": lambda: sagebrush(35, 0.16, 0.26, stems=4, years=6, stalks=0.0, tone=0.36, leafarea=0.0016),
    # Skeletons that still stand (0.98): one tall and twisted, one low and broken; with a single dead model it lay and stood everywhere in the same shape.
    "sagebrush_o": lambda: sagebrush(47, 0.98, 1.10, stems=6, stalks=0.0, leafarea=0.0026, arms=(0.3, 2.1, 4.3), bare=0.55, broken=0.26, dead=(0.0, -9.0), shape=(1.2, 1.25, 0.45, 0.60), bark="sage_old"),
    "sagebrush_p": lambda: sagebrush(52, 0.44, 1.30, stems=8, stalks=0.0, leafarea=0.0026, arms=(0.0, 1.3, 2.7, 3.9, 5.2), broken=0.42, dead=(0.0, -9.0), shape=(2.9, 1.5, 0.30, 0.65), bark="sage_old"),
    "aspen_a": lambda: aspen(91, 13.0, 4.6, 0.110, ndens=0.03, stand=0.0, minq=0.04, shed=0.025, spur=(0.85, 6.0), most=70000, crown=dict(foot=0.16, boughs=23)),
    "aspen_b": lambda: aspen(24, 11.2, 4.4, 0.088, lean=(0.012, 0.004), tone=0.46, crook=0.065, grove=3, ndens=0.05, spur=(0.85, 6.0), dead=4, most=85000, crown=dict(foot=0.10, boughs=20, ragged=0.42)),
    "aspen_c": lambda: aspen(63, 13.8, 5.0, 0.130, gap=0.6, grove=5, tone=0.36, hurt=3, ndens=0.03, stand=0.0, minq=0.04, shed=0.025, spur=(0.80, 5.0), most=103000, crown=dict(foot=0.20, boughs=24, ragged=0.45)),
    "aspen_d": lambda: aspen(41, 9.0, 3.8, 0.068, lean=(-0.02, 0.012), tone=0.44, crook=0.08, grove=3, ndens=0.03, stand=0.0, minq=0.04, shed=0.025, spur=(0.85, 6.0), dead=4, most=35500, crown=dict(foot=0.12, boughs=16)),
    "aspen_e": lambda: aspen(28, 7.2, 3.8, 0.056, tone=0.52, hurt=1, dead=3, grove=2, ndens=0.05, spur=(0.85, 6.0), most=24000, crown=dict(foot=0.05, boughs=13)),
    "aspen_f": lambda: aspen(47, 12.2, 4.4, 0.098, lean=(0.015, -0.008), tone=0.46, crook=0.065, grove=3, ndens=0.03, stand=0.0, minq=0.04, shed=0.025, spur=(0.85, 6.0), dead=14, most=42000, gaps=0.54, bald=(0.66, 0.38), crown=dict(foot=0.14, boughs=19, ragged=0.45)),
    "aspen_g": lambda: aspen(58, 10.4, 3.8, 0.082, lean=(-0.02, 0.02), tone=0.50, crook=0.085, hurt=3, grove=3, ndens=0.03, stand=0.0, minq=0.04, shed=0.025, spur=(0.85, 6.0), dead=20, most=14000, gaps=0.58, bald=(0.55, 0.62), crown=dict(foot=0.12, boughs=15, ragged=0.45)),
    "aspen_sapling_a": lambda: aspen_sapling(31, 1.9, 0.9, 0.012, 5, lean=(0.05, -0.02)),
    "aspen_sapling_b": lambda: aspen_sapling(32, 3.0, 1.3, 0.018, 7, lean=(0.035, 0.01), most=1700),
    "aspen_sapling_c": lambda: aspen_sapling(33, 4.3, 1.8, 0.028, 9, lean=(-0.02, 0.02), alpha=5.0, crook=0.09, lump=0.40, most=5200),
    "cottonwood_e": lambda: cottonwood(33, ((0.02, 0.8, 16.4, 2.2, 2.6, 2.6), (0.13, 3.0, 14.9, 2.1, 2.4, 1.8), (0.30, 3.6, 13.2, 2.2, 2.2, 1.9), (0.47, 2.9, 15.2, 2.1, 2.8, 1.7), (0.63, 3.7, 12.4, 2.2, 2.0, 1.5), (0.79, 3.3, 14.2, 2.1, 2.4, 2.2), (0.93, 3.9, 11.8, 2.1, 2.0, 1.6), (0.22, 4.6, 9.8, 1.7, 2.0, 1.8), (0.55, 4.7, 8.8, 1.7, 1.9, 1.5), (0.86, 4.6, 9.4, 1.6, 2.0, 2.0)), 0.42, 186000, years=28, lean=(0.02, 0.0), browse=1.5, gaps=0.48),
    "cottonwood_f": lambda: cottonwood(5, ((0.05, 1.0, 12.8, 2.3, 3.0, 3.2), (0.24, 3.3, 13.4, 2.3, 2.6, 2.4), (0.47, 4.0, 10.4, 2.2, 2.5, 1.9), (0.68, 3.2, 11.8, 2.2, 3.0, 2.8), (0.88, 4.2, 9.8, 2.1, 2.5, 2.0), (0.60, 2.8, 7.0, 1.6, 2.4, 1.7)), 0.30, 152000, years=27, tone=0.36, browse=1.6, gaps=0.53, bald=((1, 9.8), ), hurt=((0.8, 0.05), )),
    "cottonwood_g": lambda: cottonwood(12, ((0.0, 1.5, 13.8, 2.4, 0.6, 2.2), (0.30, 3.2, 13.4, 2.1, 0.6, 1.7), (0.64, 3.4, 10.4, 2.1, 0.6, 1.5), (0.86, 4.0, 8.8, 1.6, 1.6, 1.6), (0.48, 3.8, 12.2, 1.9, 2.0, 2.0)), 0.24, 156000, stems=3, years=28, splay=0.26, tone=0.46, browse=1.5, gaps=0.52, hurt=((0.7, 0.05), )),
    "cottonwood_h": lambda: cottonwood(8, ((0.0, 0.6, 13.6, 1.6, 2.4, 2.6), (0.20, 1.6, 10.6, 1.45, 2.3, 1.9), (0.42, 1.9, 9.4, 1.45, 2.2, 1.6), (0.62, 1.7, 10.4, 1.4, 2.3, 2.1), (0.82, 1.9, 8.8, 1.45, 2.2, 1.7)), 0.17, 84000, years=26, lean=(0.03, 0.02), tone=0.52, browse=1.5, gaps=0.52, bald=((0, 8.6), ), hurt=((0.85, 0.04), )),
    "cottonwood_i": lambda: cottonwood(17, ((0.0, 0.3, 16.6, 1.35, 2.2, 2.6), (0.30, 1.5, 15.4, 1.35, 2.0, 1.9), (0.64, 1.7, 13.4, 1.45, 1.8, 1.6), (0.90, 1.8, 11.2, 1.5, 1.8, 1.8), (0.45, 2.0, 9.0, 1.5, 1.8, 1.7)), 0.24, 114000, years=28, tone=0.40, browse=1.5, gaps=0.50, hurt=((0.85, 0.04), )),
    "cottonwood_j": lambda: cottonwood(21, ((0.03, 1.0, 13.0, 2.6, 2.8, 2.4), (0.15, 3.7, 12.5, 2.5, 2.6, 1.9), (0.32, 4.3, 11.7, 2.5, 2.5, 1.6), (0.49, 3.8, 12.4, 2.5, 2.8, 2.1), (0.66, 4.5, 11.2, 2.5, 2.4, 1.5), (0.83, 3.9, 12.0, 2.5, 2.6, 1.8), (0.24, 6.1, 9.4, 1.9, 2.4, 1.8), (0.57, 6.2, 8.6, 1.9, 2.4, 1.5), (0.75, 6.1, 9.8, 1.9, 2.4, 2.1), (0.93, 5.9, 8.8, 1.8, 2.4, 1.5), (0.41, 6.1, 9.8, 1.9, 2.5, 1.9)), 0.46, 186000, years=28, tone=0.44, browse=1.4, gaps=0.50, hurt=((0.75, 0.05), (0.88, 0.03)), etalow=-0.60, zlow=6.0, xi=0.30),
    "rabbitbrush_a": lambda: rabbitbrush(41, 0.85, 1.05, stems=16),
    "rabbitbrush_b": lambda: rabbitbrush(42, 0.68, 0.85, stems=13, tone=0.62, heads=0.55),
    "rabbitbrush_c": lambda: rabbitbrush(43, 0.52, 0.72, stems=11, tone=0.35, heads=0.25),
    "willow_a": lambda: willow(51, 2.85, 3.4, stems=36, years=8, alpha=4.8),
    "willow_b": lambda: willow(52, 2.05, 2.6, stems=30, years=7, tone=0.55, alpha=6.0),
    "willow_c": lambda: willow(53, 3.35, 3.9, stems=34, years=8, tone=0.32, alpha=4.7),
    "dead_tree": lambda: snag(61, 13.0, 8.0, 0.23),
    "log_a": lambda: log(62, 6.2, 0.21, 0.125, stubs=7, bow=0.035, ends=("cut", "torn")),
    "log_b": lambda: log(63, 4.1, 0.27, 0.19, stubs=4, bow=0.02, ends=("rotten", "torn"), fork=True, sink=0.20, flare_=0.18),
    "stump_a": lambda: stump(64, 0.42, 0.24, "cut", roots=5),
    "stump_b": lambda: stump(65, 0.85, 0.19, "torn", roots=4, lean=0.10),
    "stump_c": lambda: stump(66, 0.30, 0.30, "rotten", roots=6, lobes=0.12),
}
