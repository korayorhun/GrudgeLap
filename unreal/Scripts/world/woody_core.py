"""Growth, meshes and occlusion of the woody plants (package "woody"): shared by woody_make.py.

A plant is grown, not drawn. Every year each living bud measures the light it gets through the plant's own leaves (and its
neighbours'), the light is summed down to the root, the root hands out growth again from the bottom up (Borchert-Honda, with
apical control), shoots extend towards the light and against gravity, badly lit branches die and stay as dead wood for some
years, branches thicken by the pipe model and sag under their own weight. Leaves then stand on the shoots of the last year.

Axes inside: metres, z up. The GLB writer turns that into glTF's y up. numba makes it fast; without it the same code runs
as plain Python (hours instead of minutes for the trees)."""
import json, math, os, struct
import numpy as np
try:
    from numba import njit
except ImportError:
    def njit(*a, **k):
        if a and callable(a[0]): return a[0]
        return lambda f: f

# Growth parameters: name -> place in the vector the compiled code gets.
NAMES = ("L0 alpha lam0 lam1 nlead nlat ang angv phyl xi eta0 eta1 noise0 noise1 hmax hpow kext h shed grace pbud acro sag "
         "leafarea gexp r0 pdie keep vigsd latfirst sky_low south widthlim shedexp minq angup etalow zlow leanx leany spurs capdecay lump lumpk stand standp lumpz oval free").split()
IX = {n: i for i, n in enumerate(NAMES)}
(L0, ALPHA, LAM0, LAM1, NLEAD, NLAT, ANG, ANGV, PHYL, XI, ETA0, ETA1, NOISE0, NOISE1, HMAX, HPOW, KEXT, HV, SHED, GRACE, PBUD, ACRO, SAG,
 LEAFAREA, GEXP, R0, PDIE, KEEP, VIGSD, LATFIRST, SKYLOW, SOUTH, WIDTHLIM, SHEDEXP, MINQ, ANGUP, ETALOW, ZLOW, LEANX, LEANY, SPURS, CAPDECAY, LUMP, LUMPK, STAND, STANDP, LUMPZ, OVAL, FREE) = range(len(NAMES))
DEFAULTS = dict(L0=0.1, alpha=4.0, lam0=0.6, lam1=0.5, nlead=6, nlat=5, ang=55, angv=10, phyl=137.5, xi=0.25, eta0=0.25, eta1=0.05, noise0=0.06, noise1=0.12,
                hmax=14, hpow=4, kext=0.6, h=0.4, shed=0.12, grace=3, pbud=0.85, acro=1.0, sag=0.0, leafarea=0.008, gexp=2.3, r0=0.0015, pdie=0.15, keep=5, vigsd=0.15,
                latfirst=1.0, sky_low=1.0, south=0.25, widthlim=1e9, shedexp=1.0, minq=0.0, angup=0.0, etalow=0.0, zlow=0.0, leanx=0.0, leany=0.0, spurs=6, capdecay=0.0, lump=0.0, lumpk=1.0, stand=0.0, standp=1.5, lumpz=0.0, oval=0.0, free=0.0)


def params(**k):
    v = dict(DEFAULTS); v.update(k)
    assert set(v) == set(NAMES), set(v) ^ set(NAMES)
    return np.array([float(v[n]) for n in NAMES])


@njit(cache=True)
def sky_directions(low, south):
    """Directions the light comes from and their weights: overhead, 58 and 28 and 10 degrees up; low = share of the sky near the
    horizon (an open plain 1, the inside of a stand less), south = extra weight of the sun's side (-y here)."""
    els = (90.0, 58.0, 28.0, 10.0); ns = (1, 6, 9, 9); ws = (0.16, 0.42, 0.30 * low, 0.12 * low)
    D = np.zeros((25, 3)); W = np.zeros(25); k = 0
    for ring in range(4):
        e = els[ring] * math.pi / 180
        for j in range(ns[ring]):
            a = 2 * math.pi * (j + 0.5 * (ring % 2)) / ns[ring]
            D[k, 0] = math.cos(e) * math.cos(a); D[k, 1] = math.cos(e) * math.sin(a); D[k, 2] = math.sin(e)
            W[k] = ws[ring] / ns[ring] * (1 - south * D[k, 1]); k += 1
    return D, W / W.sum()


@njit(cache=True)
def _norm(x, y, z):
    s = math.sqrt(x * x + y * y + z * z) + 1e-12
    return x / s, y / s, z / s


@njit(cache=True)
def _rot(vx, vy, vz, ax, ay, az, ang):
    """v turned about the unit axis a."""
    c = math.cos(ang); s = math.sin(ang); d = (vx * ax + vy * ay + vz * az) * (1 - c)
    return (vx * c + (ay * vz - az * vy) * s + ax * d, vy * c + (az * vx - ax * vz) * s + ay * d, vz * c + (ax * vy - ay * vx) * s + az * d)


@njit(cache=True)
def grow(P, seed, rpos, rdir, rvig, years, cap, dims, origin, nbr, events, lobes):
    """nbr: neighbours' crowns (x, y, crown radius, final height, crown base share, leaf density, growth time).
    events: (year, share of the crown lost, 1 = keep the dead part).
    lobes: the masses a crown rounds itself into (centre x, y, z, half width, half height); where there are any, they together are its outline, in place of hmax, widthlim and lumps;
    with FREE the stem itself keeps to hmax, passes through the room between them and does not bend."""
    np.random.seed(seed)
    pos = np.zeros((cap, 3)); di = np.zeros((cap, 3)); uu = np.zeros((cap, 3)); ln = np.zeros(cap)
    par = np.full(cap, -1, np.int32); cont = np.full(cap, -1, np.int32); lat = np.full(cap, -1, np.int32)
    order = np.zeros(cap, np.int16); born = np.zeros(cap, np.int16); died = np.full(cap, 32000, np.int16); spur = np.zeros(cap, np.int16)
    term = np.zeros(cap, np.bool_); axb = np.zeros(cap, np.bool_); wax = np.zeros(cap)
    Q = np.zeros(cap); Qb = np.zeros(cap); V = np.zeros((cap, 3)); cnt = np.zeros(cap); v = np.zeros(cap); vt = np.zeros(cap); va = np.zeros(cap)
    r2 = np.zeros(cap); rad = np.zeros(cap); mass = np.zeros(cap); com = np.zeros((cap, 3)); q4 = np.zeros((cap, 4)); fall = np.zeros(cap)
    nr = rpos.shape[0]; n = 0
    for i in range(nr):
        x, y, z = _norm(rdir[i, 0], rdir[i, 1], rdir[i, 2])
        pos[n, 0] = rpos[i, 0]; pos[n, 1] = rpos[i, 1]; pos[n, 2] = rpos[i, 2]; di[n, 0] = x; di[n, 1] = y; di[n, 2] = z
        a, b, c = _norm(1 - x * x, -x * y, -x * z) if abs(x) < 0.8 else _norm(-y * x, 1 - y * y, -y * z)
        a, b, c = _rot(a, b, c, x, y, z, np.random.random() * 6.283)
        uu[n, 0] = a; uu[n, 1] = b; uu[n, 2] = c; term[n] = True; n += 1
    h = P[HV]; nx, ny, nz = dims
    D, W = sky_directions(P[SKYLOW], P[SOUTH]); nd = D.shape[0]
    lad = np.zeros((nx, ny, nz), np.float32)
    log = np.zeros((years, 6)); lp = np.random.random(6) * 6.283; ztop = 0.5
    for t in range(years + 1):        # the last round only measures the light of the finished crown
        # --- the leaf density the light has to pass
        lad[:] = 0
        for k in range(nbr.shape[0]):
            H = nbr[k, 3] * (1 - math.exp(-(t + 2) / nbr[k, 6])); zb = nbr[k, 4] * H; cz = 0.5 * (H + zb); rz = 0.5 * (H - zb) + 1e-6; R = nbr[k, 2] * (0.3 + 0.7 * H / nbr[k, 3])
            for ix in range(max(0, int((nbr[k, 0] - R - origin[0]) / h)), min(nx, int((nbr[k, 0] + R - origin[0]) / h) + 1)):
                for iy in range(max(0, int((nbr[k, 1] - R - origin[1]) / h)), min(ny, int((nbr[k, 1] + R - origin[1]) / h) + 1)):
                    ex = (origin[0] + (ix + 0.5) * h - nbr[k, 0]) / R; ey = (origin[1] + (iy + 0.5) * h - nbr[k, 1]) / R; e2 = ex * ex + ey * ey
                    if e2 >= 1: continue
                    for iz in range(max(0, int((zb - origin[2]) / h)), min(nz, int((H - origin[2]) / h) + 1)):
                        ez = (origin[2] + (iz + 0.5) * h - cz) / rz
                        if e2 + ez * ez < 1: lad[ix, iy, iz] += nbr[k, 5]
        iv = 1.0 / (h * h * h)
        for i in range(n):
            if died[i] < 32000 or not (term[i] or born[i] >= t - 1): continue
            ix = int((pos[i, 0] - origin[0]) / h); iy = int((pos[i, 1] - origin[1]) / h); iz = int((pos[i, 2] - origin[2]) / h)
            if 0 <= ix < nx and 0 <= iy < ny and 0 <= iz < nz: lad[ix, iy, iz] += P[LEAFAREA] * iv * (1.0 if term[i] else 0.6)
        # --- light at every bud, and where it comes from
        for i in range(n):
            Qb[i] = 0.0
            if died[i] < 32000 or not (term[i] or axb[i]): continue
            q = 0.0; sx = 0.0; sy = 0.0; sz = 0.0
            for d in range(nd):
                tau = 0.0; s = 0.75
                while tau < 6.0:
                    ix = int((pos[i, 0] + D[d, 0] * s * h - origin[0]) / h); iy = int((pos[i, 1] + D[d, 1] * s * h - origin[1]) / h); iz = int((pos[i, 2] + D[d, 2] * s * h - origin[2]) / h)
                    if ix < 0 or iy < 0 or iz >= nz or ix >= nx or iy >= ny or iz < 0: break
                    tau += lad[ix, iy, iz]; s += 1.0
                tr = W[d] * math.exp(-P[KEXT] * tau * h)
                q += tr; sx += tr * D[d, 0]; sy += tr * D[d, 1]; sz += tr * D[d, 2]
            if P[STAND] > 0: q *= math.exp(-P[STAND] * min(1.0, max(0.0, (ztop - 1.5) / 3)) * max(0.0, 1 - pos[i, 2] / ztop) ** P[STANDP])      # a closed stand of the same height around the tree
            Qb[i] = q; V[i, 0], V[i, 1], V[i, 2] = _norm(sx, sy, sz)
        if t == years: break
        # --- light summed towards the root
        for i in range(n - 1, -1, -1):
            if died[i] < 32000: Q[i] = 0; cnt[i] = 0; continue
            q = 0.0; c = 1.0
            if term[i]: q += Qb[i]
            if axb[i]: q += Qb[i] * wax[i]
            if cont[i] >= 0: q += Q[cont[i]]; c += cnt[cont[i]]
            if lat[i] >= 0: q += Q[lat[i]]; c += cnt[lat[i]]
            Q[i] = q; cnt[i] = c
        # --- growth handed out from the root up
        lam0 = P[LAM0] * math.exp(-P[CAPDECAY] * t); season = max(0.35, 1 + P[VIGSD] * np.random.normal())
        for i in range(n):
            if par[i] < 0: v[i] = P[ALPHA] * Q[i] * rvig[i] * season if died[i] == 32000 else 0.0
            if died[i] < 32000: continue
            qm = Qb[i] if term[i] else (Q[cont[i]] if cont[i] >= 0 else 0.0)
            ql = Q[lat[i]] if lat[i] >= 0 else (Qb[i] * wax[i] if axb[i] else 0.0)
            l = lam0 if order[i] == 0 else P[LAM1]
            s = l * qm + (1 - l) * ql + 1e-12
            vm = v[i] * l * qm / s; vl = v[i] * (1 - l) * ql / s
            if term[i]: vt[i] = vm
            elif cont[i] >= 0: v[cont[i]] = vm
            if lat[i] >= 0: v[lat[i]] = vl
            elif axb[i]: va[i] = vl
        # --- shoots
        n0 = n
        for i in range(n0):
            if died[i] < 32000: continue
            for side in range(2):
                if side == 0:
                    if not term[i]: continue
                    g = vt[i]; o = order[i]
                else:
                    if not axb[i] or born[i] == t: continue
                    g = va[i] * P[LATFIRST]; o = order[i] + 1
                # the outline the plant can reach: uneven, with lumps of the size lumpk
                k1 = 6.283 / P[LUMPK]; lu = 1 + P[LUMP] * (0.6 * math.sin(k1 * pos[i, 0] + lp[0]) * math.sin(k1 * pos[i, 1] + lp[1]) + 0.4 * math.sin(1.9 * k1 * pos[i, 0] + lp[2]) * math.sin(1.7 * k1 * pos[i, 1] + lp[3]))
                up = 1 - min(1.0, max(0.0, pos[i, 2] / (P[HMAX] * lu))) ** P[HPOW]
                an = math.atan2(pos[i, 1], pos[i, 0]); zz = min(1.0, max(0.0, pos[i, 2] / P[HMAX])); wl = 1 + 0.7 * P[LUMP] * (math.sin(3 * an + lp[4]) + 0.5 * math.sin(5 * an + lp[5])) + P[LUMPZ] * (math.sin(k1 * pos[i, 2] / 1.5 + 2 * an + lp[0]) + 0.6 * math.sin(k1 * pos[i, 2] / 0.8 - 3 * an + lp[1])); rr = math.sqrt(pos[i, 0] ** 2 + pos[i, 1] ** 2) / (P[WIDTHLIM] * max(0.3, wl) * (1 - P[OVAL] * (1 - math.sin(math.pi * zz ** 0.85))))
                if rr > 1: up *= math.exp(-6 * (rr - 1))
                if lobes.shape[0] > 0 and P[FREE] > 0 and order[i] + side == 0: up = 1 - min(1.0, max(0.0, pos[i, 2] / P[HMAX])) ** P[HPOW]
                elif lobes.shape[0] > 0:
                    e2 = 1.0 if P[FREE] == 0 else 9.0
                    for k in range(lobes.shape[0]): e2 = min(e2, ((pos[i, 0] - lobes[k, 0]) ** 2 + (pos[i, 1] - lobes[k, 1]) ** 2) / lobes[k, 3] ** 2 + ((pos[i, 2] - lobes[k, 2]) / lobes[k, 4]) ** 2)
                    if P[FREE] > 0: e2 /= max(0.3, wl) ** 2      # the masses' own borders are ragged
                    up = 1 - e2 ** (0.5 * P[HPOW])
                    if order[i] + side > 0: up *= min(1.0, max(0.0, (pos[i, 2] - 0.3) / 0.6))      # a low branch turns aside before the ground
                g *= max(up, 0.0)
                nm = int(g * (0.8 + 0.4 * np.random.random())); nm = min(nm, int(P[NLEAD]) if o == 0 else int(P[NLAT]))
                if nm <= 0 or n + nm >= cap:
                    if side == 0:
                        spur[i] += 1
                        if o > 0 and spur[i] > P[SPURS] and np.random.random() < P[PDIE]: term[i] = False
                        elif Qb[i] < P[MINQ] and t - born[i] >= 1 and np.random.random() < 0.6: term[i] = False
                    elif np.random.random() < P[PDIE]: axb[i] = False
                    continue
                L = P[L0] * min(1.25, max(0.55, 0.5 + 0.5 * g / nm)) * (0.85 + 0.3 * np.random.random())
                dx = di[i, 0]; dy = di[i, 1]; dz = di[i, 2]; ux = uu[i, 0]; uy = uu[i, 1]; uz = uu[i, 2]
                if side == 1:
                    a = (P[ANG] + P[ANGV] * np.random.normal()) * math.pi / 180
                    if P[ANGUP] > 0:   # buds on the upper side come out steeper than those below
                        a *= 1 - P[ANGUP] * uz
                    c = math.cos(a); s = math.sin(a); ox = dx; oy = dy; oz = dz
                    dx = c * ox + s * ux; dy = c * oy + s * uy; dz = c * oz + s * uz
                    ux = c * ux - s * ox; uy = c * uy - s * oy; uz = c * uz - s * oz
                    ux, uy, uz = _rot(ux, uy, uz, dx, dy, dz, np.random.random() * 6.283)
                sd = P[NOISE0] if o == 0 else P[NOISE1]
                eta = P[ETA0] if o == 0 else P[ETA1]
                if o > 0 and P[ETALOW] != 0 and pos[i, 2] < P[ZLOW]: eta += P[ETALOW] * (1 - pos[i, 2] / P[ZLOW])
                prev = i
                for k in range(nm):
                    dx += P[XI] * V[i, 0] + sd * np.random.normal() + P[LEANX]; dy += P[XI] * V[i, 1] + sd * np.random.normal() + P[LEANY]; dz += P[XI] * V[i, 2] + eta + sd * np.random.normal()
                    dx, dy, dz = _norm(dx, dy, dz)
                    s = ux * dx + uy * dy + uz * dz; ux, uy, uz = _norm(ux - s * dx, uy - s * dy, uz - s * dz)
                    ux, uy, uz = _rot(ux, uy, uz, dx, dy, dz, (P[PHYL] + 12 * np.random.normal()) * math.pi / 180)
                    l = L * (1.0 if k < nm - 1 or nm < 3 else 0.7)
                    pos[n, 0] = pos[prev, 0] + dx * l; pos[n, 1] = pos[prev, 1] + dy * l; pos[n, 2] = pos[prev, 2] + dz * l
                    di[n, 0] = dx; di[n, 1] = dy; di[n, 2] = dz; uu[n, 0] = ux; uu[n, 1] = uy; uu[n, 2] = uz; ln[n] = l
                    par[n] = prev; order[n] = o; born[n] = t
                    f = (k + 1.0) / nm; ac = P[ACRO]
                    wax[n] = f ** ac if ac >= 0 else (1 - 0.85 * f) ** (-ac)
                    axb[n] = np.random.random() < P[PBUD]
                    if k == 0 and side == 1: lat[i] = n
                    else: cont[prev] = n
                    prev = n; n += 1
                term[prev] = True
                if side == 0: term[i] = False
                else: axb[i] = False
        # --- damage: a storm or a drought takes a large branch
        for e in range(events.shape[0]):
            if int(events[e, 0]) != t: continue
            best = -1; bd = 1e9; tot = cnt[0] + 1
            for i in range(nr, n0):
                if died[i] == 32000 and cnt[i] > 4:
                    dd = abs(cnt[i] / tot - events[e, 1]) + 0.04 * np.random.random()
                    if dd < bd: bd = dd; best = i
            if best > 0: died[best] = t; fall[best] = 1 - events[e, 2]
        # --- badly lit branches die
        for i in range(nr, n):
            p = par[i]
            if died[p] < 32000:
                if died[i] == 32000: died[i] = died[p]
                continue
            if died[i] == 32000 and lat[p] == i and t - born[i] >= P[GRACE]:
                if Q[i] < P[SHED] * max(1.0, cnt[i]) ** P[SHEDEXP] + P[MINQ]: died[i] = t
        # --- thickness by the pipe model (dead branches count in part: their pipes stay in the trunk)
        g2 = P[GEXP]
        for i in range(n): r2[i] = 0.0
        for i in range(n - 1, -1, -1):
            tip = P[R0] ** g2
            if r2[i] < tip: r2[i] = tip
            nr_ = r2[i] ** (1 / g2)
            rad[i] = max(rad[i], nr_)
            if par[i] >= 0:
                r2[par[i]] += r2[i] * (1.0 if died[i] == 32000 else 0.45)
        zt = 0.0
        for i in range(n):
            if died[i] == 32000:
                log[t, 0] += 1
                if term[i]: log[t, 1] += 1; log[t, 5] += Qb[i]
                zt = max(zt, pos[i, 2])
        ztop = max(0.5, zt); log[t, 2] = zt; log[t, 3] = n; log[t, 4] = rad[0]
        # --- weight bends the branches a little every year
        if P[SAG] > 0:
            for i in range(n):
                m = 700 * math.pi * rad[i] ** 2 * ln[i] + (0.25 * P[LEAFAREA] if (term[i] or born[i] == t) and died[i] == 32000 else 0.0)
                mass[i] = m; com[i, 0] = m * pos[i, 0]; com[i, 1] = m * pos[i, 1]; com[i, 2] = m * pos[i, 2]
            for i in range(n - 1, -1, -1):
                p = par[i]
                if p >= 0: mass[p] += mass[i]; com[p, 0] += com[i, 0]; com[p, 1] += com[i, 1]; com[p, 2] += com[i, 2]
            for i in range(n):
                p = par[i]
                if p < 0: q4[i, 0] = 1; q4[i, 1] = 0; q4[i, 2] = 0; q4[i, 3] = 0; continue
                w = q4[p, 0]; x = q4[p, 1]; y = q4[p, 2]; z = q4[p, 3]
                lx = com[i, 0] / mass[i] - pos[p, 0]; ly = com[i, 1] / mass[i] - pos[p, 1]; arm = math.sqrt(lx * lx + ly * ly)
                if arm > 1e-6 and not (P[FREE] > 0 and order[i] == 0):      # a stem that has not branched yet is thin as a whip and would lie down
                    a = min(0.04, P[SAG] * 1e-9 * mass[i] * arm * ln[i] / rad[i] ** 4)
                    # turn from horizontal lever towards down: axis = lever x down
                    ax = -ly / arm; ay = lx / arm; s = math.sin(a / 2); cw = math.cos(a / 2); bx = ax * s; by = ay * s
                    w, x, y, z = cw * w - bx * x - by * y, cw * x + bx * w + by * z, cw * y + by * w - bx * z, cw * z + bx * y - by * x
                q4[i, 0] = w; q4[i, 1] = x; q4[i, 2] = y; q4[i, 3] = z
            for i in range(n):
                w = q4[i, 0]; x = q4[i, 1]; y = q4[i, 2]; z = q4[i, 3]
                for a in (di, uu):
                    vx = a[i, 0]; vy = a[i, 1]; vz = a[i, 2]
                    tx = 2 * (y * vz - z * vy); ty = 2 * (z * vx - x * vz); tz = 2 * (x * vy - y * vx)
                    a[i, 0] = vx + w * tx + y * tz - z * ty; a[i, 1] = vy + w * ty + z * tx - x * tz; a[i, 2] = vz + w * tz + x * ty - y * tx
                p = par[i]
                if p >= 0:
                    for k in range(3): pos[i, k] = pos[p, k] + di[i, k] * ln[i]
    return n, pos, di, uu, ln, par, cont, lat, order, born, died, rad, term, Qb, fall, spur, log


class Skeleton:
    """The grown plant as arrays, dead wood already weathered away as far as its age says."""
    def __init__(s, P, seed, roots, years, extent, cap=400000, neighbours=(), events=(), lobes=()):
        rp = np.array([r[0] for r in roots], float); rd = np.array([r[1] for r in roots], float); rv = np.zeros(cap); rv[:len(roots)] = [r[2] for r in roots]
        h = P[HV]; (x0, x1), (y0, y1), (z0, z1) = extent
        dims = (int((x1 - x0) / h) + 1, int((y1 - y0) / h) + 1, int((z1 - z0) / h) + 1); org = np.array([x0, y0, z0], float)
        nb = np.array(neighbours, float).reshape(-1, 7); ev = np.array(events, float).reshape(-1, 3)
        r = grow(P, seed, rp, rd, rv, years, cap, dims, org, nb, ev, np.array(lobes, float).reshape(-1, 5)); n = r[0]
        s.n = n; s.years = years; s.P = P
        for name, a in zip("pos dir u len par cont lat order born died rad term light fall spur".split(), r[1:]): setattr(s, name, a[:n].copy())
        s.alive = s.died == 32000
        s.removed = np.zeros(n, bool); s.log = r[-1]

    def weather(s, seed, keep, fine=1.0):
        """Dead wood breaks away from its thin end: after `keep` years about everything thinner than 1 cm is gone."""
        rng = np.random.default_rng(seed); age = np.where(s.alive, 0, s.years - 1 - s.died)
        life = keep * (0.35 + 40 * fine * s.rad) * np.exp(0.35 * rng.standard_normal(s.n))
        gone = (~s.alive) & ((age > life) | (s.fall > 0))
        for i in range(s.n):
            if s.par[i] >= 0 and gone[s.par[i]]: gone[i] = True
        s.removed = gone; return s

    def rescale_radii(s, base, tip=None, g=None):
        """Thickness again from the finished tree, with the exponent that gives the wanted radius at the foot."""
        tip = tip or s.P[R0]
        w = np.where(s.alive, 1.0, 0.5)
        def run(ge):
            a = np.zeros(s.n); t = tip ** ge
            for i in range(s.n - 1, -1, -1):
                if a[i] < t: a[i] = t
                if s.par[i] >= 0: a[s.par[i]] += a[i] * w[i]
            return a ** (1 / ge)
        if g is None:
            lo, hi = 1.6, 4.5
            for _ in range(14):
                g = 0.5 * (lo + hi); r = run(g)[s.par < 0].max()
                if r > base: lo = g
                else: hi = g
        s.rad = run(g); s.g = g; return s

    def axes(s):
        """Node chains, each starting at the node it leaves its parent from (its own first point is that node)."""
        out = []
        starts = [i for i in range(s.n) if not s.removed[i] and (s.par[i] < 0 or s.lat[s.par[i]] == i)]
        for i in starts:
            c = [i]
            while s.cont[c[-1]] >= 0 and not s.removed[s.cont[c[-1]]]: c.append(int(s.cont[c[-1]]))
            out.append((int(s.par[i]), np.array(c, int)))
        return out


# ---------------------------------------------------------------------------------------------------------------- meshes

def unit(a):
    return a / np.maximum(np.linalg.norm(a, axis=-1, keepdims=True), 1e-12)


class Part:
    """One primitive being collected: positions, normals, two UV sets, four colour channels, triangles."""
    def __init__(s): s.P, s.N, s.U, s.W, s.C, s.I, s.n = [], [], [], [], [], [], 0

    def add(s, P, N, U, W, C, I):
        P = np.asarray(P, np.float32).reshape(-1, 3); k = len(P)
        if not k: return
        s.P.append(P); s.N.append(np.asarray(N, np.float32).reshape(-1, 3)); s.U.append(np.asarray(U, np.float32).reshape(-1, 2)); s.W.append(np.asarray(W, np.float32).reshape(-1, 2))
        s.C.append(np.asarray(C, np.float32).reshape(-1, 4)); s.I.append(np.asarray(I, np.int64).reshape(-1, 3) + s.n); s.n += k

    def done(s):
        if not s.P: return None
        return [np.concatenate(a) for a in (s.P, s.N, s.U, s.W, s.C, s.I)]

    def triangles(s): return sum(len(i) for i in s.I)


def spline(P, R, step, least=1):
    """Catmull-Rom through the points, resampled so that no piece is longer than step(r) metres; also returns the place 0..n-1."""
    P = np.asarray(P, float); n = len(P)
    if n < 3:
        k = max(least, int(np.ceil(np.linalg.norm(P[-1] - P[0]) / step(R.mean())))); t = np.linspace(0, n - 1, k + 1)
        return P[0] + (P[-1] - P[0]) * (t / (n - 1))[:, None], np.interp(t, np.arange(n), R), t
    E = np.concatenate([[2 * P[0] - P[1]], P, [2 * P[-1] - P[-2]]]); out, ts = [], []
    for i in range(n - 1):
        a, b, c, d = E[i:i + 4]; k = max(least, int(np.ceil(np.linalg.norm(c - b) / step(0.5 * (R[i] + R[i + 1]))))); t = np.arange(k)[:, None] / k
        out.append(0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t ** 2 + (3 * b - a - 3 * c + d) * t ** 3)); ts.append(i + t[:, 0])
    out.append(P[-1:]); ts.append([n - 1.0]); ts = np.concatenate(ts)
    return np.concatenate(out), np.interp(ts, np.arange(n), R), ts


def frames(P, seed_dir=None):
    """Directions along a line and two cross directions that turn as little as possible (parallel transport)."""
    T = np.empty_like(P); T[1:-1] = P[2:] - P[:-2]; T[0] = P[1] - P[0]; T[-1] = P[-1] - P[-2]; T = unit(T)
    a = np.array([0.0, 0, 1]) if abs(T[0, 2]) < 0.9 else np.array([1.0, 0, 0])
    if seed_dir is not None: a = seed_dir
    U = np.empty_like(P); u = unit(a - T[0] * (a @ T[0])); U[0] = u
    for i in range(1, len(P)):
        u = u - T[i] * (u @ T[i]); u = u / (np.linalg.norm(u) + 1e-12); U[i] = u
    return T, U, np.cross(T, U)


class Bark:
    """How a bark texture lies on wood. The picture is `width` metres around and `height` metres along. zones: rough (repeats),
    change (once) and smooth (repeats) as shares of the height, or None when the whole picture repeats."""
    def __init__(s, name, width, height, rough=None, change=None, smooth=None, switch=0.0, relief=None, depth=0.0):
        s.name, s.width, s.height, s.rough, s.change, s.smooth, s.switch, s.relief, s.depth = name, width, height, rough, change, smooth, switch, relief, depth

    def pieces(s, q, R, rng, start_rough):
        """Cuts a branch into texture pieces: list of (q0, q1, v0, v1), q being texture metres along the branch."""
        end = q[-1]; out = []; H = s.height
        if s.rough is None:
            c = -rng.random() * H
            while c < end: out.append((c, c + H, 0.0, 1.0)); c += H
            return out
        c = 0.0
        if start_rough:
            lr = (s.rough[1] - s.rough[0]) * H; big = R > s.switch
            qs = q[np.nonzero(big)[0][-1]] if big.any() else 0.0; k = max(0, int(round(qs / lr))) if lr > 0 else 0
            for _ in range(k): out.append((c, c + lr, *s.rough)); c += lr
            lc = (s.change[1] - s.change[0]) * H; out.append((c, c + lc, *s.change)); c += lc
        ls = (s.smooth[1] - s.smooth[0]) * H
        if not start_rough: c = -rng.random() * ls
        while c < end: out.append((c, c + ls, *s.smooth)); c += ls
        return out


def _relief(img, u, v):
    """Bilinear look-up in a height picture (row 0 = top of the picture = v 0 in glTF)."""
    h, w = img.shape; x = (u % 1.0) * w - 0.5; y = (v % 1.0) * h - 0.5; x0 = np.floor(x).astype(int); y0 = np.floor(y).astype(int); fx = x - x0; fy = y - y0
    a = img[y0 % h, x0 % w]; b = img[y0 % h, (x0 + 1) % w]; c = img[(y0 + 1) % h, x0 % w]; d = img[(y0 + 1) % h, (x0 + 1) % w]
    return (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy


def tube(part, P, R, bark, rng, sides, tint_v, rnd, tint_u=None, start_rough=True, lobes=0.0, relief=0.0, flare=None, cap=True, seed_dir=None, occl=None, tiles=None, twist=0.0, first=0.0):
    """A branch as a closed skin. P, R: line and radii; sides(r) -> corners; tint_u: palette place per point (bark tint);
    lobes: how far from round (share of the radius); relief: share of the bark's real depth put into the shape itself;
    flare(theta, s, r) -> radius factor; first: metres of the start that lie hidden in the parent."""
    seg = np.linalg.norm(np.diff(P, axis=0), axis=1); s = np.concatenate([[0], np.cumsum(seg)]); rb = max(np.interp(first, s, R), 1e-4)
    if tiles is None: tiles = max(1, int(round(2 * np.pi * rb / bark.width)))
    circ = 2 * np.pi * np.maximum(R, 0.15 * rb); share = circ[0] / bark.width; mirror = share < 0.55      # thin wood shows only a part of the picture, there and back again
    if mirror: dq = seg * min(2.5, share ** -0.5) * np.clip(2 * rb / (R[1:] + R[:-1] + 1e-9), 1, 3)
    else: dq = seg * tiles * bark.width / (0.5 * (circ[1:] + circ[:-1]))
    q = np.concatenate([[0], np.cumsum(dq)])
    pcs = bark.pieces(q, R, rng, start_rough); cuts = np.array(sorted({c for a, b, _, _ in pcs for c in (a, b) if 1e-6 < c < q[-1] - 1e-6}))
    qq = np.unique(np.concatenate([q, cuts])) if len(cuts) else q
    keep = np.concatenate([[True], np.diff(qq) > 1e-7]); qq = qq[keep]
    X = np.stack([np.interp(qq, q, P[:, k]) for k in range(3)], 1); r = np.interp(qq, q, R); ss = np.interp(qq, q, s); tu = np.interp(qq, q, tint_u) if tint_u is not None else np.full(len(qq), 0.5)
    T, U, V = frames(X, seed_dir); want = np.array([max(4, sides(x)) for x in r]); n = int(sides(rb)); top = 0
    while n >> top >= 14 and (n >> top) >= 2 * want.min() and top < 4: top += 1
    n = int(math.ceil(n / 2 ** top)) * 2 ** top; lev = np.zeros(len(qq), int)      # corners are halved where the stem has become thin enough
    for i in range(1, len(qq)): lev[i] = min(lev[i - 1] + 1, top) if n >> lev[i - 1] >= 2 * want[i] and lev[i - 1] < top else lev[i - 1]
    th = np.linspace(0, 2 * np.pi, n + 1); ct, st = np.cos(th), np.sin(th)
    turn = twist * ss; ph = rng.random(4) * 6.283
    lob = np.zeros((len(qq), n + 1))
    if lobes > 0:
        w = ss / max(rb, 1e-3); a = th[None] ; lob = lobes * (0.55 * np.cos(2 * a + ph[0] + 0.10 * w[:, None]) + 0.35 * np.cos(3 * a + ph[1] - 0.07 * w[:, None]) + 0.22 * np.cos(5 * a + ph[2] + 0.05 * w[:, None]))
    rr = r[:, None] * (1 + lob)
    if flare is not None: rr = rr * flare(th[None], ss[:, None], r[:, None])
    uj = (share * min(2.5, share ** -0.5) * 0.5 * (1 - np.abs(1 - th / np.pi)) if mirror else np.linspace(0, tiles, n + 1)) + rng.random()
    D = ct[None, :, None] * U[:, None] + st[None, :, None] * V[:, None]
    for q0, q1, v0, v1 in pcs:
        i = np.nonzero((qq >= q0 - 1e-6) & (qq <= q1 + 1e-6))[0]
        if len(i) < 2: continue
        v = v0 + (qq[i] - q0) / (q1 - q0) * (v1 - v0); uu = np.broadcast_to(uj[None] + turn[i][:, None], (len(i), n + 1)); vv = np.repeat(v[:, None], n + 1, 1); rad = rr[i]
        A = np.ones_like(rad)
        if bark.relief is not None and relief > 0:
            edge = 0.5 / bark.relief.shape[0]; h = _relief(bark.relief, uu, np.clip(1 - vv, 1 - v1 + edge, 1 - v0 - edge) if v1 - v0 > 0.01 else 1 - vv); scale = np.clip(2 * np.pi * r[i] / (tiles * bark.width), 0.1, 1.2)[:, None]
            rad = rad + (h - 0.75) * bark.depth * scale * relief; A = 0.72 + 0.28 * np.clip(h * 1.25, 0, 1)
        Q = X[i][:, None] + D[i] * rad[..., None]; N = unit(D[i] - T[i][:, None] * np.gradient(r, ss + 1e-9 * np.arange(len(ss)))[i][:, None, None].clip(-0.7, 0.7))
        vv = 1 - vv     # pictures are stored upright: their upper edge is glTF's v = 0
        k = len(i); L = lev[i]; W = np.stack([np.repeat(tu[i][:, None], n + 1, 1), np.full((k, n + 1), tint_v)], -1); C = np.zeros((k, n + 1, 4)); C[..., 0] = rnd; C[..., 3] = A
        if L[0] == L[-1]:
            t = 1 << L[0]; m = n >> L[0]; pick = np.zeros((k, n + 1), bool); pick[:, ::t] = True
            a = (np.arange(k - 1)[:, None] * (m + 1) + np.arange(m)[None]).ravel(); I = np.concatenate([np.stack([a, a + 1, a + m + 2], 1), np.stack([a, a + m + 2, a + m + 1], 1)])
        else:
            pick = np.zeros((k, n + 1), bool); I = []; o = 0
            for j in range(k):
                m = n >> L[j]; pick[j, ::1 << L[j]] = True
                if j < k - 1:
                    p = o + m + 1; a = np.arange(m)
                    if L[j + 1] == L[j]: I += [np.stack([o + a, o + a + 1, p + a + 1], 1), np.stack([o + a, p + a + 1, p + a], 1)]
                    else: a = np.arange(m // 2); I += [np.stack([o + 2 * a, o + 2 * a + 1, p + a], 1), np.stack([o + 2 * a + 1, p + a + 1, p + a], 1), np.stack([o + 2 * a + 1, o + 2 * a + 2, p + a + 1], 1)]
                    o = p
            I = np.concatenate(I)
        part.add(Q[pick], N[pick], np.stack([uu, vv], -1)[pick], W[pick], C[pick], I)
    e = slice(0, n + 1, 1 << lev[-1]); vq = 1 - pcs[-1][2] - 0.04
    if isinstance(cap, str): stem_end(part, cap, X[-1], T[-1], D[-1][e], rr[-1][e], uj[e] + turn[-1], (bark.height, pcs[-1][2] + (qq[-1] - pcs[-1][0]) / (pcs[-1][1] - pcs[-1][0]) * (pcs[-1][3] - pcs[-1][2])), tu[-1], tint_v, rnd, rng, bark, relief * float(np.clip(2 * np.pi * r[-1] / (tiles * bark.width), 0.1, 1.2)))
    elif cap:
        e = slice(0, n, 1 << lev[-1]); m = n >> lev[-1]; c = X[-1] + T[-1] * r[-1] * 0.35; ring = X[-1] + D[-1][e] * rr[-1][e, None]; Q = np.concatenate([ring, [c]]); I = np.stack([np.arange(m), (np.arange(m) + 1) % m, np.full(m, m)], 1)
        part.add(Q, np.tile(T[-1], (m + 1, 1)) * 0.8 + unit(np.concatenate([D[-1][e], [T[-1]]])) * 0.4, np.concatenate([np.stack([uj[e], np.full(m, vq)], 1), [[uj.mean(), vq + 0.02]]]),
                 np.tile([tu[-1], tint_v], (m + 1, 1)), np.tile([rnd, 0, 0, 0.8], (m + 1, 1)), I)


def stem_end(part, kind, C, T, D, R, u, tile, tone, tint_v, rnd, rng, bark, relief):
    """The end of dead wood. torn: a crown of splinters, higher on one side; cut: sawn, with drying cracks from the middle; rotten: a
    worn rim around a hollow. D, R, u: directions, radii and texture places round the stem, the first repeated at the end."""
    m = len(R) - 1; th = 2 * np.pi * np.arange(m + 1) / m; r = float(R.mean()); wrap = lambda a: np.append(a, a[0]); side = np.maximum(0, np.cos(th - rng.random() * 6.283)) ** 2; rnd1 = lambda k=1.0: wrap(rng.random(m) ** k)
    soft = lambda a: wrap((a[:-1] * 2 + np.roll(a[:-1], 1) + np.roll(a[:-1], -1)) / 4); H = lambda x: np.broadcast_to(x, (m + 1,)).astype(float)
    if kind == "torn":
        def plates(mean, k):          # wood splits along the grain into slats: neighbours share a height, steps between them
            w = np.zeros(m); i = 0
            while i < m: n = int(rng.integers(1, k)); w[i:i + n] = rng.random() ** 2.2; i += n
            w = np.roll(w, rng.integers(m)); return wrap(r * mean * (0.10 + w) * (0.35 + 1.0 * side[:-1]) + 0.05 * r * rng.random(m))
        k = max(3, m // 9); e1 = plates(1.5, k); e2 = plates(1.9, k); e3 = plates(1.3, k); low = lambda f: r * (f + 0.10 * rnd1())
        rows = [(1.0, H(0)), (0.99, 0.5 * e1), (0.95, e1), (0.86, 0.97 * e1), (0.80, low(0.03)), (0.77, e2), (0.66, 0.96 * e2), (0.58, low(0.02)), (0.52, e3), (0.36, 0.94 * e3), (0.28, low(0.0)), (0.0, H(0.04 * r))]; dark = (1, 1, 1, 0.95, 0.55, 0.9, 0.9, 0.5, 0.85, 0.85, 0.5, 0.5)
    elif kind == "rotten":
        a = soft(soft(rnd1())); e = r * (0.05 + 0.55 * a + 0.35 * side + 0.12 * rnd1(2)); rows = [(1.0, H(0)), (0.95, 0.8 * e), (0.86, e), (0.76, 0.75 * e), (0.68, -0.30 * r + 0.2 * e), (0.45, H(-0.62 * r) + 0.1 * r * rnd1()), (0.0, H(-0.68 * r))]; dark = (1, 1, 1, 0.8, 0.45, 0.3, 0.28)
    else:
        q = np.zeros(m + 1)
        for _ in range(rng.integers(4, 8)): w = rng.uniform(0.6, 1.3) * 2 * np.pi / m; q = np.maximum(q, rng.uniform(0.3, 1) * np.maximum(0, 1 - np.abs((th - rng.random() * 6.283 + np.pi) % (2 * np.pi) - np.pi) / w))
        q[-1] = q[0]; tilt = 0.10 * r * np.cos(th - rng.random() * 6.283)
        rows = [(1.0, H(0)), (0.985, 0.012 * r + tilt - 0.05 * q * r), (0.88, 0.02 * r + tilt * 0.88 - 0.22 * q * r), (0.62, 0.02 * r + tilt * 0.62 - 0.30 * q * r), (0.34, 0.025 * r + tilt * 0.34 - 0.20 * q * r), (0.12, 0.02 * r + tilt * 0.12 - 0.05 * q * r), (0.0, H(0.02 * r))]; dark = (1, 1, 0.95, 0.9, 0.9, 0.9, 0.9)
    base = R.copy()
    tile, v0 = tile if isinstance(tile, tuple) else (tile, 0.37)
    if bark.relief is not None and relief > 0: h = _relief(bark.relief, u, np.full(m + 1, 1 - v0)); R = R + (h - 0.75) * bark.depth * relief; base = R      # the end goes on where the stem's picture stops
    P = []; V = []; path = np.zeros(m + 1); last = None
    for f, h in rows:
        q = C + D * ((base if f == 1.0 else R) * f)[:, None] + T * h[:, None]; path = path + (np.linalg.norm(q - last, axis=1) if last is not None else 0); last = q; P.append(q); V.append(v0 + path / tile)
    P = np.array(P); K = len(rows); a = (np.arange(K - 1)[:, None] * (m + 1) + np.arange(m)[None]).ravel(); I = np.concatenate([np.stack([a, a + 1, a + m + 2], 1), np.stack([a, a + m + 2, a + m + 1], 1)])
    F = np.cross(P.reshape(-1, 3)[I[:, 1]] - P.reshape(-1, 3)[I[:, 0]], P.reshape(-1, 3)[I[:, 2]] - P.reshape(-1, 3)[I[:, 0]]); N = np.zeros((K * (m + 1), 3))
    for k in range(3): np.add.at(N, I[:, k], F)
    N = N.reshape(K, m + 1, 3); s2 = N[:, 0] + N[:, -1]; N[:, 0] = s2; N[:, -1] = s2; N[-1] = T; N[0] = unit(N[0]) * 0.5 + D * 0.5; ok = np.linalg.norm(F, axis=1) > 1e-12
    A = np.repeat(np.array(dark, float)[:, None], m + 1, 1); part.add(P, unit(N.reshape(-1, 3) + 1e-9), np.stack([np.broadcast_to(u, (K, m + 1)), 1 - np.array(V)], -1), np.tile([tone, tint_v], (K * (m + 1), 1)), np.stack([np.full(K * (m + 1), rnd), np.zeros(K * (m + 1)), np.zeros(K * (m + 1)), A.ravel()], 1), I[ok])


@njit(cache=True)
def _twigs(off, P, R, Uc, S, phase, V, N, UV, PU, own, I):
    """Thin wood as prisms that end in a point. own: line number per vertex."""
    nv = 0; ni = 0
    for m in range(off.shape[0] - 1):
        a = off[m]; b = off[m + 1]; k = b - a; n = S[m]
        if k < 2: continue
        tx, ty, tz = _norm(P[a + 1, 0] - P[a, 0], P[a + 1, 1] - P[a, 1], P[a + 1, 2] - P[a, 2])
        if abs(tz) < 0.9: ux, uy, uz = _norm(-tz * tx, -tz * ty, 1 - tz * tz)
        else: ux, uy, uz = _norm(1 - tx * tx, -tx * ty, -tx * tz)
        total = 0.0
        for i in range(a + 1, b): total += math.sqrt((P[i, 0] - P[i - 1, 0]) ** 2 + (P[i, 1] - P[i - 1, 1]) ** 2 + (P[i, 2] - P[i - 1, 2]) ** 2)
        s = 0.0; base = nv
        for i in range(a, b):
            if i > a: s += math.sqrt((P[i, 0] - P[i - 1, 0]) ** 2 + (P[i, 1] - P[i - 1, 1]) ** 2 + (P[i, 2] - P[i - 1, 2]) ** 2)
            lo = max(a, i - 1); hi = min(b - 1, i + 1); tx, ty, tz = _norm(P[hi, 0] - P[lo, 0], P[hi, 1] - P[lo, 1], P[hi, 2] - P[lo, 2])
            d = ux * tx + uy * ty + uz * tz; ux, uy, uz = _norm(ux - d * tx, uy - d * ty, uz - d * tz)
            wx = ty * uz - tz * uy; wy = tz * ux - tx * uz; wz = tx * uy - ty * ux
            cnt = 1 if i == b - 1 else n
            for j in range(cnt):
                an = phase[m] + 2 * math.pi * j / n; c = math.cos(an); q = math.sin(an); nx = c * ux + q * wx; ny = c * uy + q * wy; nz = c * uz + q * wz
                r = 0.0 if cnt == 1 else R[i]
                V[nv, 0] = P[i, 0] + nx * r; V[nv, 1] = P[i, 1] + ny * r; V[nv, 2] = P[i, 2] + nz * r
                if cnt == 1: nx = tx; ny = ty; nz = tz
                N[nv, 0] = nx; N[nv, 1] = ny; N[nv, 2] = nz; UV[nv, 0] = j / n; UV[nv, 1] = s / (total + 1e-9); PU[nv] = Uc[i]; own[nv] = m; nv += 1
        for i in range(k - 1):
            r0 = base + i * n
            for j in range(n):
                j1 = (j + 1) % n
                if i == k - 2: I[ni, 0] = r0 + j; I[ni, 1] = r0 + j1; I[ni, 2] = r0 + n; ni += 1
                else:
                    I[ni, 0] = r0 + j; I[ni, 1] = r0 + j1; I[ni, 2] = r0 + n + j1; ni += 1
                    I[ni, 0] = r0 + j; I[ni, 1] = r0 + n + j1; I[ni, 2] = r0 + n + j; ni += 1
    return nv, ni


def twigs(part, lines, radii, tones, sides, row_v, rng):
    """lines: list of (K,3) point lists; radii and tones (palette place) per point; sides: corners per line."""
    if not lines: return
    off = np.concatenate([[0], np.cumsum([len(l) for l in lines])]).astype(np.int64); P = np.concatenate(lines).astype(float); R = np.concatenate(radii).astype(float); U = np.concatenate(tones).astype(float); S = np.asarray(sides, np.int64)
    k = np.diff(off); nv = int(((k - 1) * S + 1).sum()); ni = int(((2 * (k - 1) - 1) * S).sum()); V = np.empty((nv, 3)); N = np.empty((nv, 3)); UV = np.empty((nv, 2)); PU = np.empty(nv); own = np.empty(nv, np.int64); I = np.empty((ni, 3), np.int64)
    a, b = _twigs(off, P, R, U, S, rng.random(len(lines)) * 6.283, V, N, UV, PU, own, I); assert a == nv and b == ni, (a, nv, b, ni)
    rv = np.broadcast_to(np.asarray(row_v, float), (len(lines),))[own]; C = np.zeros((nv, 4)); C[:, 0] = rng.random(len(lines))[own]; C[:, 3] = 1
    part.add(V, N, UV, np.stack([PU, rv], 1), C, I)


@njit(cache=True)
def _thin(P, tol):
    n = P.shape[0]; keep = np.zeros(n, np.bool_); keep[0] = True; i = 0
    while i < n - 1:
        j = n - 1
        while j > i + 1:
            dx = P[j, 0] - P[i, 0]; dy = P[j, 1] - P[i, 1]; dz = P[j, 2] - P[i, 2]; L = math.sqrt(dx * dx + dy * dy + dz * dz) + 1e-12; dx /= L; dy /= L; dz /= L; h = 0.0
            for k in range(i + 1, j):
                wx = P[k, 0] - P[i, 0]; wy = P[k, 1] - P[i, 1]; wz = P[k, 2] - P[i, 2]; cx = wy * dz - wz * dy; cy = wz * dx - wx * dz; cz = wx * dy - wy * dx; h = max(h, math.sqrt(cx * cx + cy * cy + cz * cz))
            if h <= tol: break
            j = i + max(1, (j - i) // 2)
        keep[j] = True; i = j
    return keep


def thin_out(P, R, tol):
    """Leaves out points of a line that lie within tol of the straight piece between their neighbours."""
    return np.nonzero(_thin(np.ascontiguousarray(P, float), float(tol)))[0]


# Leaf shapes: (along 0..1, across -1..1 of the half width) and triangles; the first point is the foot.
SHAPES = {
    "wedge": (((0, 0), (0.55, -0.60), (0.55, 0.60), (0.96, -1), (1.0, 0.85)), ((0, 2, 1), (1, 2, 4), (1, 4, 3))),
    "kite": (((0, 0), (0.70, -1), (0.74, 1), (1, 0.0)), ((0, 3, 1), (0, 2, 3))),
    "chip": (((0, 0), (0.95, -1), (1.0, 0.9)), ((0, 2, 1),)),
    # A sagebrush leaf: a blunt wedge. Where Nanite leaves out leaves it widens those that stay by pushing every open edge outwards, and a sharp corner goes up to three times as far as a blunt one: at twenty metres
    # kites had become ragged arrows of ten centimetres, a bush of paper cut-outs (0.97). This one only grows.
    "tooth": (((0, -0.34), (0, 0.34), (0.96, -1), (1.0, 0.94)), ((0, 1, 3), (0, 3, 2))),
    "wedge4": (((0, 0), (0.55, -0.55), (0.55, 0.55), (0.93, -1), (0.93, 1), (1.0, 0.0)), ((0, 2, 1), (1, 2, 4), (1, 4, 3), (3, 4, 5))),
    "lance": (((0, 0), (0.28, -0.92), (0.28, 0.92), (0.66, -0.72), (0.66, 0.72), (1, 0)), ((0, 5, 1), (1, 5, 3), (0, 2, 5), (2, 4, 5))),
    "lance2": (((0, 0), (0.38, -1), (0.38, 1), (1, 0)), ((0, 3, 1), (0, 2, 3))),
    "lance3": (((0, 0), (0.30, -1), (0.37, 0.95), (0.71, -0.56), (1, 0)), ((0, 4, 1), (1, 4, 3), (0, 2, 4))),
    "disc": (((0, 0), (0.30, -0.92), (0.30, 0.92), (0.80, -0.72), (0.84, 0.66), (1, 0)), ((0, 5, 1), (1, 5, 3), (0, 2, 5), (2, 4, 5))),
    "round": (((0, 0), (0.10, -0.62), (0.10, 0.62), (0.42, -1), (0.42, 1), (0.78, -0.62), (0.78, 0.62), (1, 0)), ((0, 7, 1), (1, 7, 3), (3, 7, 5), (0, 2, 7), (2, 4, 7), (4, 6, 7))),
    "needle": (((0, -1), (0, 1), (0.6, 1), (1, 0)), ((0, 1, 2), (0, 2, 3))),
    "linear": (((0, -0.55), (0, 0.55), (0.5, -1), (0.5, 1), (1, 0)), ((0, 1, 3), (0, 3, 2), (2, 3, 4))),
}


def leaves(part, shape, base, d, n, length, width, tone, row_v, rnd, stalk=None, bend=0.0, fold=0.25, round_=0.45, twist=0.0, thin=1.0, stalk_w=0.0012, foot_w=0.0):
    """Leaves from a shape: base (N,3) foot of the blade, d along it, n its upper side. stalk: (N,3) where the stalk leaves the twig."""
    pts, tri = SHAPES[shape]; pts = np.array(pts, float); tri = np.array(tri); N = len(base)
    if not N: return
    d = unit(d); n = unit(n - d * (n * d).sum(-1, keepdims=True)); side = np.cross(d, n); L = np.broadcast_to(length, (N,)).astype(float); W = np.broadcast_to(width, (N,)).astype(float); bend = np.broadcast_to(bend, (N,)).astype(float); tw = np.broadcast_to(twist, (N,)).astype(float); fold = np.broadcast_to(fold, (N,)).astype(float)
    s = pts[:, 0]; t = pts[:, 1]; a = tw[:, None] * s[None]; ca = np.cos(a)[..., None]; sa = np.sin(a)[..., None]; sd = side[:, None] * ca + n[:, None] * sa; nn = n[:, None] * ca - side[:, None] * sa
    half = 0.5 * W[:, None] * t[None]
    P = base[:, None] + d[:, None] * (s[None] * L[:, None] * (1 - 0.25 * np.abs(bend)[:, None] * s[None]))[..., None] + sd * half[..., None] + nn * (np.abs(half) * fold[:, None])[..., None] - n[:, None] * (bend[:, None] * L[:, None] * s[None] ** 2)[..., None]
    NN = unit(nn - sd * (t[None] * (fold[:, None] - round_))[..., None] * -1.0 * -1.0 + d[:, None] * (2 * bend[:, None] * s[None])[..., None])
    V = len(pts); f = 0.0
    if stalk is not None:
        ls = np.linalg.norm(base - stalk, axis=1); f = ls / (ls + L); f = f[:, None]
    va = f + (1 - f) * s[None] if stalk is not None else np.broadcast_to(s[None], (N, V)); U = np.stack([np.broadcast_to((t[None] + 1) / 2, (N, V)), va], -1)
    tone = np.broadcast_to(tone, (N,)); rnd = np.broadcast_to(rnd, (N,)); rv = np.broadcast_to(row_v, (N,)); Wt = np.stack([np.broadcast_to(tone[:, None], (N, V)), np.broadcast_to(rv[:, None], (N, V))], -1)
    C = np.empty((N, V, 4)); C[..., 0] = rnd[:, None]; C[..., 1] = 0; C[..., 2] = np.broadcast_to(thin, (N,))[:, None]; C[..., 3] = 1
    if stalk is not None:
        o = unit(np.cross(base - stalk, n) + 1e-9) * stalk_w * 0.5; Q = np.stack([stalk - o, stalk + o], 1); P = np.concatenate([P, Q], 1); NN = np.concatenate([NN, np.repeat(n[:, None], 2, 1)], 1)
        U = np.concatenate([U, np.tile(np.array([[0.4, 0.0], [0.6, 0.0]])[None], (N, 1, 1))], 1); Wt = np.concatenate([Wt, Wt[:, :2]], 1); C = np.concatenate([C, C[:, :2] * np.array([1, 1, 0.5, 1])], 1); tri = np.concatenate([tri, [[V, V + 1, 0]]]); V += 2
    I = (tri[None] + (np.arange(N) * V)[:, None, None]).reshape(-1, 3)
    part.add(P, NN, U, Wt, C, I)


# ------------------------------------------------------------------------------------------------------------- occlusion

@njit(cache=True)
def _open(lad, h, ground, k, D, W):
    nx, ny, nz = lad.shape; out = np.zeros((nx, ny, nz), np.float32)
    for x in range(nx):
        for y in range(ny):
            for z in range(nz):
                q = 0.0
                for d in range(D.shape[0]):
                    px = x + 0.5; py = y + 0.5; pz = z + 0.5; tau = 0.0; s = 1.0
                    while tau < 5.0:
                        ix = int(px + D[d, 0] * s); iy = int(py + D[d, 1] * s); iz = int(pz + D[d, 2] * s)
                        if ix < 0 or iy < 0 or iz < 0 or ix >= nx or iy >= ny or iz >= nz: break
                        tau += lad[ix, iy, iz] * h * k; s += 1.0
                    q += W[d] * math.exp(-tau)
                out[x, y, z] = q
    return out


class Occlusion:
    """How open every place in the crown is: light from the whole sky weakened by the leaf area on the way (Beer's law). to: from where, rings of (degrees up, directions, weight):
    SKY, or EYES, which asks how much of a place somebody on the road beside the tree can see."""
    SKY = ((90, 1, .10), (62, 6, .34), (35, 10, .34), (12, 10, .16), (-12, 8, .06)); EYES = ((3, 14, .55), (18, 14, .45))

    def __init__(s, P, area, h, k=0.55, floor=0.0, to=SKY):
        P = np.asarray(P, float); lo = P.min(0) - 2 * h; hi = P.max(0) + 2 * h; lo[2] = min(lo[2], floor); s.lo, s.h = lo, h
        dims = np.ceil((hi - lo) / h).astype(int) + 1; lad = np.zeros(dims, np.float32); i = ((P - lo) / h).astype(int)
        np.add.at(lad, (i[:, 0], i[:, 1], i[:, 2]), np.broadcast_to(area, (len(P),)) / h ** 3)
        D = []; W = []
        for e, n, w in to:
            for j in range(n):
                a = 2 * math.pi * (j + 0.37 * (e % 7)) / n; D.append((math.cos(math.radians(e)) * math.cos(a), math.cos(math.radians(e)) * math.sin(a), math.sin(math.radians(e)))); W.append(w / n)
        s.vol = _open(lad, h, floor, k, np.array(D), np.array(W)); s.lad = lad

    def at(s, P):
        q = (np.asarray(P, float) - s.lo) / s.h - 0.5; i = np.floor(q).astype(int); f = q - i; o = 0
        for a in (0, 1):
            for b in (0, 1):
                for c in (0, 1):
                    j = [np.clip(i[..., m] + (a, b, c)[m], 0, s.vol.shape[m] - 1) for m in range(3)]
                    o = o + s.vol[j[0], j[1], j[2]] * (f[..., 0] if a else 1 - f[..., 0]) * (f[..., 1] if b else 1 - f[..., 1]) * (f[..., 2] if c else 1 - f[..., 2])
        return o


def noise3(P, size, seed):
    """Smooth random field, about -1..1, with lumps of `size` metres."""
    r = np.random.default_rng(seed).random((32, 32, 32)); q = np.asarray(P, float) / size + 100.0; i = np.floor(q).astype(int); f = q - i; f = f * f * (3 - 2 * f); o = 0
    for a in (0, 1):
        for b in (0, 1):
            for c in (0, 1): o = o + r[(i[..., 0] + a) % 32, (i[..., 1] + b) % 32, (i[..., 2] + c) % 32] * (f[..., 0] if a else 1 - f[..., 0]) * (f[..., 1] if b else 1 - f[..., 1]) * (f[..., 2] if c else 1 - f[..., 2])
    return 2 * o - 1


# ------------------------------------------------------------------------------------------------------------ glTF binary

def write_glb(path, name, parts, materials, images):
    """parts: [(Part arrays, material index)]; materials: glTF material dicts; images: relative file names. z up in, y up out."""
    js = {"asset": {"version": "2.0", "generator": "woody"}, "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"mesh": 0, "name": name}], "meshes": [{"name": name, "primitives": []}],
          "materials": materials, "accessors": [], "bufferViews": [], "buffers": [{}]}
    if images: js["images"] = [{"uri": u, "name": os.path.splitext(os.path.basename(u))[0]} for u in images]; js["textures"] = [{"source": i, "sampler": 0} for i in range(len(images))]; js["samplers"] = [{"magFilter": 9729, "minFilter": 9987, "wrapS": 10497, "wrapT": 10497}]
    blob = []; size = 0
    def view(a, target, comp, typ, extra=None):
        nonlocal size
        b = a.tobytes(); b += b"\0" * (-len(b) % 4); js["bufferViews"].append({"buffer": 0, "byteOffset": size, "byteLength": a.nbytes, "target": target}); size += len(b); blob.append(b)
        js["accessors"].append({"bufferView": len(js["bufferViews"]) - 1, "componentType": comp, "count": len(a) if typ != "SCALAR" else a.size, "type": typ, **(extra or {})}); return len(js["accessors"]) - 1
    for arr, mat in parts:
        P, N, U, W, C, I = arr; G = lambda a: np.stack([a[:, 0], a[:, 2], -a[:, 1]], 1).astype("<f4")
        p = G(P); att = {"POSITION": view(p, 34962, 5126, "VEC3", {"min": p.min(0).tolist(), "max": p.max(0).tolist()}), "NORMAL": view(G(unit(N.astype(float))), 34962, 5126, "VEC3"),
                         "TEXCOORD_0": view(U.astype("<f4"), 34962, 5126, "VEC2"), "TEXCOORD_1": view(W.astype("<f4"), 34962, 5126, "VEC2"),
                         "COLOR_0": view((np.clip(C, 0, 1) * 255 + 0.5).astype(np.uint8), 34962, 5121, "VEC4", {"normalized": True})}
        js["meshes"][0]["primitives"].append({"attributes": att, "indices": view(I.astype("<u4").ravel(), 34963, 5125, "SCALAR"), "material": mat})
    js["buffers"][0]["byteLength"] = size; j = json.dumps(js, separators=(",", ":")).encode(); j += b" " * (-len(j) % 4)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".part", "wb") as f:
        f.write(struct.pack("<4sII", b"glTF", 2, 12 + 8 + len(j) + 8 + size) + struct.pack("<II", len(j), 0x4E4F534A) + j + struct.pack("<II", size, 0x004E4942))
        for b in blob: f.write(b)
    os.replace(path + ".part", path)
    return os.path.getsize(path)


# ------------------------------------------------------------------------------------------------------- shoots and leaves

@njit(cache=True)
def _stations(tips, par, pos, born, length, spacing, jitter, seed, year, ages, cap):
    """Places along the youngest wood, from each tip backwards: position, direction towards the tip, distance from the tip, turn."""
    np.random.seed(seed); P = np.empty((cap, 3)); D = np.empty((cap, 3)); S = np.empty(cap); A = np.empty(cap); T = np.empty(cap, np.int32); n = 0
    for k in range(tips.shape[0]):
        i = tips[k]; s = 0.0; nxt = spacing[k] * (0.15 + 0.2 * np.random.random()); az = np.random.random() * 6.283
        while par[i] >= 0 and s < length[k] and year - born[i] <= ages[k]:
            p = par[i]; dx = pos[i, 0] - pos[p, 0]; dy = pos[i, 1] - pos[p, 1]; dz = pos[i, 2] - pos[p, 2]; L = math.sqrt(dx * dx + dy * dy + dz * dz) + 1e-9
            while nxt <= s + L and nxt < length[k]:
                if n >= cap: return n, P, D, S, A, T
                f = (nxt - s) / L; P[n, 0] = pos[i, 0] - dx * f; P[n, 1] = pos[i, 1] - dy * f; P[n, 2] = pos[i, 2] - dz * f; D[n, 0] = dx / L; D[n, 1] = dy / L; D[n, 2] = dz / L
                S[n] = nxt; A[n] = az; T[n] = k; n += 1; az += 2.39996 + 0.25 * np.random.normal(); nxt += spacing[k] * (1 + jitter * (2 * np.random.random() - 1))
            s += L; i = p
    return n, P, D, S, A, T


def stations(sk, tips, length, spacing, seed, jitter=0.35, ages=3):
    k = len(tips); length = np.broadcast_to(length, (k,)).astype(float); spacing = np.broadcast_to(spacing, (k,)).astype(float); cap = int((length / spacing).sum() * 2 + 1000)
    n, P, D, S, A, T = _stations(np.asarray(tips, np.int64), sk.par, sk.pos, sk.born, length, spacing, jitter, seed, sk.years, np.broadcast_to(np.asarray(ages), (k,)).astype(np.int64), cap)
    return P[:n], D[:n], S[:n], A[:n], T[:n]


def around(D, A):
    """Unit vectors square to D at angle A."""
    a = np.where(np.abs(D[:, 2:3]) < 0.95, (0.0, 0.0, 1.0), (1.0, 0.0, 0.0)); u = unit(np.cross(a, D)); v = np.cross(D, u)
    return u * np.cos(A)[:, None] + v * np.sin(A)[:, None]


class Plant:
    """Collects one plant: leaf slot (palette) and bark slot, then measures it, shades it and writes it."""
    def __init__(s, name, bark): s.name, s.bark, s.leaf, s.wood = name, bark, Part(), Part()

    def finish(s, occ, leaf_floor=0.12):
        """Height share into G, openness into A."""
        out = []; top = max(max(p[:, 2].max() for p in a.P) for a in (s.leaf, s.wood) if a.P)
        for part in (s.leaf, s.wood):
            a = part.done()
            if a is None: out.append(None); continue
            P, N, U, W, C, I = a; C[:, 1] = np.clip(P[:, 2] / top, 0, 1); o = np.empty(len(P))
            for k in range(0, len(P), 200000): o[k:k + 200000] = occ.at(P[k:k + 200000] + N[k:k + 200000] * (0.3 * occ.h if part is s.wood else 0.0))
            C[:, 3] *= np.clip(leaf_floor + (1 - leaf_floor) * o / 0.95, 0, 1); out.append([P, N, U, W, C, I])
        s.arrays, s.top = out, top
        return s

    def triangles(s): return s.leaf.triangles(), s.wood.triangles()


def triangles_of(arrays, palette, wood=(0.3, 0.27, 0.22)):
    """For the quick preview: corners, face normals, linear colours, occlusion, thinness of a finished plant."""
    P, N, C, A, B = [], [], [], [], []
    for k, a in enumerate(arrays):
        if a is None: continue
        p, n, u, w, c, i = a; P.append(p[i].astype(float)); N.append(unit(n[i].mean(1).astype(float))); A.append(c[i, 3].mean(1)); B.append(c[i, 2].max(1))
        if k == 0:
            h, wd, _ = palette.shape; q = w[i].mean(1); C.append(palette[np.clip((q[:, 1] * h).astype(int), 0, h - 1), np.clip((q[:, 0] * wd).astype(int), 0, wd - 1)])
        else: C.append(np.tile(wood, (len(i), 1)))
    return [np.concatenate(a) for a in (P, N, C, A, B)]
