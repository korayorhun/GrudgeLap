"""Growth of the conifers (package "conifer"): shared by conifer_trees.py and conifer_patch.py.

A conifer is grown year by year. The leader adds one piece a year and a whorl of buds; every branch adds one piece a year, shorter with its age and with
the shade it stands in; its side shoots do the same. What gets too little light through the tree's own needles (and its neighbours') dies and stays as
dead wood until it breaks away. Old wood sags, young tips turn up again. The spires of the spruce, the open tufted crown of the lodgepole pine, bare
lower trunks inside a stand and skirts down to the ground outside it all come out of the same rules with other numbers (conifer_trees.py).

Axes inside: metres, z up. numba makes it fast; without it the same code runs as plain Python (hours instead of seconds)."""
import math

import numpy as np

try:
    from numba import njit
except ImportError:
    def njit(*a, **k):
        if a and callable(a[0]):
            return a[0]
        return lambda f: f

# The numbers a species grows by: name, value unless said otherwise, meaning. The compiled code gets them as a vector.
TABLE = (
    ("nw", 4.5, "branches in a whorl"), ("nwsd", 0.9, "their spread"), ("ni", 0.0, "branches between the whorls per metre of leader"), ("vi", 0.55, "vigour of those"),
    ("e1", 0.40, "a young branch's growth as a share of the leader's"), ("tau1", 25.0, "years in which a branch's growth fades"), ("gam1", 1.0, "how suddenly"),
    ("vsd1", 0.25, "spread of the branches' vigour"), ("vsd2", 0.30, "of the side shoots'"),
    ("start1", 55.0, "a branch's first direction above the horizontal, degrees"), ("tip1", 35.0, "the direction its tip keeps to"), ("ease1", 5.0, "years between the two"),
    ("sag1", 40.0, "how far old wood sags, degrees"), ("tsag1", 20.0, "in how many years"),
    ("dens2", 8.0, "side shoots per metre of branch"), ("end2", 1.6, "side shoots at the end of a year's piece"), ("lbr2", 0.035, "metres a piece needs to be long for the latter"),
    ("r2", 0.60, "their growth as a share of the piece they stand on"), ("tau2", 9.0, "years in which it fades"), ("b2", 50.0, "their angle to the branch"), ("b2sd", 8.0, "its spread"),
    ("roll2", 25.0, "how far they leave the branch's flat plane, degrees (180: all round)"), ("tip2", 10.0, "the direction their tips turn to"), ("c2", 0.25, "how fast"), ("sag2", 20.0, "sag"), ("tsag2", 8.0, "years"),
    ("dens3", 14.0, "the same for the shoots on the side shoots"), ("end3", 1.2, ""), ("lbr3", 0.03, ""), ("r3", 0.55, ""), ("tau3", 5.0, ""), ("b3", 48.0, ""), ("roll3", 25.0, ""), ("tip3", 10.0, ""), ("c3", 0.25, ""), ("sag3", 10.0, ""), ("tsag3", 6.0, ""),
    ("last3", 14.0, "years before the end in which those shoots are followed one by one"), ("imp3", 1.2, "their needles before that, as a share of the side shoots'"),
    ("ny", 6.0, "years a needle lives"), ("la", 0.05, "needle area per metre of shoot, square metres (one side)"), ("kext", 0.5, "how strongly needles stop light"),
    ("qh", 0.35, "light at which growth is half"), ("qmin", 0.12, "light below which a shoot starves"), ("grace", 3.0, "years it takes"), ("lmin", 0.012, "the shortest piece a healthy shoot adds"),
    ("pd1", 0.003, "chance of an accident per branch and year"), ("pd2", 0.012, "per side shoot and year"), ("wob1", 3.0, "crookedness of branches, degrees a piece"), ("wob2", 7.0, "of side shoots"),
    ("skylow", 1.0, "share of the light that comes from near the horizon (inside a stand less)"), ("south", 0.2, "extra light from the south"),
    ("stand", 0.0, "how much a closed stand of the same height around the tree takes away at its foot (0: open ground)"), ("standp", 1.3, "how that grows with the depth below the tops"),
    ("rei", 0.0, "new side shoots per metre of old branch and year (spruces and firs renew themselves)"), ("reiage", 6.0, "age of the wood they come from"), ("reiv", 0.055, "metres they add in their first year"), ("drop", 14.0, "years after which dead side shoots have fallen"),
    ("orders", 3.0, "orders of branching that are followed"), ("snow", 0.0, "extra sag of the lowest three metres' branches, degrees"), ("skirt", 1.0, "length of the lowest branches as a share"),
    ("short", 0.35, "the piece a starved shoot still adds, as a share of lmin"), ("life", 1000.0, "years after which side shoots begin to die of age"), ("haz", 0.30, "how fast they do: chance per year at twice that age"),
)
NAMES = [t[0] for t in TABLE]
IX = {n: i for i, n in enumerate(NAMES)}
(NW, NWSD, NI, VI, E1, TAU1, GAM1, VSD1, VSD2, START1, TIP1, EASE1, SAG1, TSAG1, DENS2, END2, LBR2, R2, TAU2, B2, B2SD, ROLL2, TIP2, C2, SAG2, TSAG2, DENS3, END3, LBR3, R3, TAU3, B3, ROLL3, TIP3, C3,
 SAG3, TSAG3, LAST3, IMP3, NY, LA, KEXT, QH, QMIN, GRACE, LMIN, PD1, PD2, WOB1, WOB2, SKYLOW, SOUTH, STAND, STANDP, REI, REIAGE, REIV, DROP, ORDERS, SNOW, SKIRT, SHORT, LIFE, HAZ) = range(len(NAMES))
ALIVE = 32000


def params(**given):
    values = {t[0]: t[1] for t in TABLE}
    unknown = set(given) - set(values)
    assert not unknown, unknown
    values.update(given)
    return np.array([float(values[n]) for n in NAMES])


@njit(cache=True)
def sky_directions(low, south):
    """Directions the light comes from and their weights: overhead, 58, 30 and 12 degrees up."""
    els = (90.0, 58.0, 30.0, 12.0)
    ns = (1, 6, 9, 9)
    ws = (0.14, 0.40, 0.32 * low, 0.14 * low)
    D = np.zeros((25, 3))
    W = np.zeros(25)
    k = 0
    for ring in range(4):
        e = els[ring] * math.pi / 180
        for j in range(ns[ring]):
            a = 2 * math.pi * (j + 0.5 * (ring % 2)) / ns[ring]
            D[k, 0], D[k, 1], D[k, 2] = math.cos(e) * math.cos(a), math.cos(e) * math.sin(a), math.sin(e)
            W[k] = ws[ring] / ns[ring] * (1 - south * D[k, 1])
            k += 1
    return D, W / W.sum()


@njit(cache=True)
def _openness(lad, h, k, D, W, out, reach):
    """Share of the sky's light that arrives in every cell of the grid through the needle area lad (square metres per cubic metre)."""
    nx, ny, nz = lad.shape
    top = 0
    for x in range(nx):
        for y in range(ny):
            for z in range(nz - 1, -1, -1):
                if lad[x, y, z] > 0:
                    if z > top:
                        top = z
                    break
    for x in range(nx):
        for y in range(ny):
            for z in range(min(nz, top + 3)):
                q = 0.0
                for d in range(D.shape[0]):
                    tau = 0.5 * lad[x, y, z] * h * k
                    s = 1.0
                    while tau < 5.0 and s < reach:
                        ix, iy, iz = int(x + 0.5 + D[d, 0] * s), int(y + 0.5 + D[d, 1] * s), int(z + 0.5 + D[d, 2] * s)
                        if ix < 0 or iy < 0 or ix >= nx or iy >= ny or iz > top:
                            break
                        tau += lad[ix, iy, iz] * h * k
                        s += 1.0
                    q += W[d] * math.exp(-tau)
                out[x, y, z] = q
            for z in range(min(nz, top + 3), nz):
                out[x, y, z] = 1.0


@njit(cache=True)
def _neighbours(lad, nbr, org, h, share):
    """Needle area of the trees around: cones (x, y, radius at the foot of the crown, height, height of the crown's foot, area per cubic metre), grown by `share`."""
    nx, ny, nz = lad.shape
    for k in range(nbr.shape[0]):
        H, zb, R = nbr[k, 3] * share, nbr[k, 4] * share, nbr[k, 2] * (0.35 + 0.65 * share)
        for ix in range(max(0, int((nbr[k, 0] - R - org[0]) / h)), min(nx, int((nbr[k, 0] + R - org[0]) / h) + 1)):
            for iy in range(max(0, int((nbr[k, 1] - R - org[1]) / h)), min(ny, int((nbr[k, 1] + R - org[1]) / h) + 1)):
                e = math.sqrt((org[0] + (ix + 0.5) * h - nbr[k, 0]) ** 2 + (org[1] + (iy + 0.5) * h - nbr[k, 1]) ** 2)
                for iz in range(max(0, int((zb - org[2]) / h)), min(nz, int((H - org[2]) / h) + 1)):
                    z = org[2] + (iz + 0.5) * h
                    if e < R * min(1.0, 1.15 * (H - z) / max(H - zb, 0.1)) ** 0.8:
                        lad[ix, iy, iz] += nbr[k, 5]


@njit(cache=True)
def _place(P, t, n, gp, ga, gj, gb, gl, gw, gv, ao, af, apu, ar, ab, abeta, X, D, psi, phi, trunk, taxis):
    """Where every piece of the tree is in year t: X its end, D its direction. Pieces come after the piece they grow from."""
    rad = math.pi / 180
    for i in range(n):
        a = ga[i]
        o = ao[a]
        p = gp[i]
        if o == 0:
            k = taxis[a]
            y = gb[i]
            for c in range(3):
                X[i, c] = trunk[k, y + 1, c]
                D[i, c] = trunk[k, y + 1, c] - trunk[k, y, c]
            s = math.sqrt(D[i, 0] ** 2 + D[i, 1] ** 2 + D[i, 2] ** 2) + 1e-12
            for c in range(3):
                D[i, c] /= s
            psi[i], phi[i] = math.atan2(D[i, 1], D[i, 0]), math.asin(max(-1.0, min(1.0, D[i, 2])))
            continue
        age = t - gb[i]
        j = gj[i]
        if o == 1:
            f0 = P[TIP1] + (P[START1] - P[TIP1]) * math.exp(-j / P[EASE1])
            sag = P[SAG1] + (P[SNOW] * max(0.0, 1 - X[apu[a], 2] / 3.0) if P[SNOW] > 0 else 0.0)
            el = f0 + abeta[a] - sag * (1 - math.exp(-age / P[TSAG1])) + gw[i]
            he = ar[a] + gv[i]
        else:
            if o == 2:
                tip, c_, sg, ts = P[TIP2], P[C2], P[SAG2], P[TSAG2]
            else:
                tip, c_, sg, ts = P[TIP3], P[C3], P[SAG3], P[TSAG3]
            q = apu[a]
            first = phi[q] / rad + abeta[a] * math.sin(ar[a])
            keep = math.exp(-c_ * j)
            el = tip + (first - tip) * keep - sg * (1 - math.exp(-age / ts)) + gw[i]
            # near the vertical a heading means little: the side shoots of a steep piece stand round it
            turn = abeta[a] * math.cos(ar[a]) / max(0.35, math.cos(phi[q]))
            he = psi[q] / rad + max(-150.0, min(150.0, turn)) * (0.35 + 0.65 * keep) + gv[i]
        el = max(-80.0, min(86.0, el))
        ce, se = math.cos(el * rad), math.sin(el * rad)
        D[i, 0], D[i, 1], D[i, 2] = ce * math.cos(he * rad), ce * math.sin(he * rad), se
        psi[i], phi[i] = he * rad, el * rad
        if j == 0:
            q = apu[a]
            f = (1 - af[a]) * gl[q]
            for c in range(3):
                X[i, c] = X[q, c] - D[q, c] * f + D[i, c] * gl[i]
        else:
            for c in range(3):
                X[i, c] = X[p, c] + D[i, c] * gl[i]


@njit(cache=True)
def grow(P, seed, inc, trunk, tstart, tparent, years, cap, acap, h, dims, org, nbr, share, climate, deaths):
    """inc: metres the leader adds each year. trunk (stems, years + 1, 3): where the stems' yearly nodes lie; tstart, tparent: a stem's first year and the
    stem it forks from. share: the neighbours' size each year as a share of the final one. climate: each year's growth, about 1.
    deaths: rows (year, lowest height, highest height, chance): a storm, a drought or snow kills branches there."""
    np.random.seed(seed)
    move = np.zeros(cap, np.int32)
    gp = np.full(cap, -1, np.int32)      # the pieces of wood: the piece before, their axis, their number on it, year, length, crookedness
    ga = np.zeros(cap, np.int32)
    gj = np.zeros(cap, np.int32)
    gb = np.zeros(cap, np.int32)
    gl = np.zeros(cap)
    gw = np.zeros(cap)
    gv = np.zeros(cap)
    X = np.zeros((cap, 3))
    D = np.zeros((cap, 3))
    psi = np.zeros(cap)
    phi = np.zeros(cap)
    ao = np.zeros(acap, np.int32)        # the axes: order, the piece they stand on and where on it, first year, year of death, vigour, last piece, pieces, roll or heading, angle
    apu = np.full(acap, -1, np.int32)
    af = np.ones(acap)
    ab = np.zeros(acap, np.int32)
    ad = np.full(acap, ALIVE, np.int32)
    av = np.ones(acap)
    al = np.full(acap, -1, np.int32)
    an = np.zeros(acap, np.int32)
    ar = np.zeros(acap)
    abeta = np.zeros(acap)
    ap = np.full(acap, -1, np.int32)     # the axis they stand on
    abase = np.zeros(acap)               # metres its growth is a share of
    low = np.zeros(acap, np.int32)       # years without enough light
    light = np.ones(acap)
    taxis = np.full(acap, -1, np.int32)
    nx, ny, nz = dims
    lad = np.zeros((nx, ny, nz), np.float32)
    opn = np.ones((nx, ny, nz), np.float32)
    Dir, W = sky_directions(P[SKYLOW], P[SOUTH])
    iv = 1.0 / (h * h * h)
    orders = int(P[ORDERS])
    n = 0
    na = 0
    stems = trunk.shape[0]
    stem_axis = np.full(stems, -1, np.int32)
    ztop = 0.3
    turn = np.random.random() * 360
    for t in range(years):
        first_new = n
        na0 = na
        for k in range(stems):
            if tstart[k] == t:
                ao[na], ab[na], taxis[na] = 0, t, k
                if tparent[k] >= 0:
                    apu[na] = al[stem_axis[tparent[k]]]
                    ap[na] = stem_axis[tparent[k]]
                stem_axis[k] = na
                na += 1
        # ---- every living axis adds this year's piece
        for a in range(na):
            if ad[a] != ALIVE or ab[a] > t or n >= cap - 2 or (apu[a] < 0 and ao[a] > 0):
                continue
            o = ao[a]
            age = t - ab[a]
            if o == 0:
                k = taxis[a]
                L = math.sqrt((trunk[k, t + 1, 0] - trunk[k, t, 0]) ** 2 + (trunk[k, t + 1, 1] - trunk[k, t, 1]) ** 2 + (trunk[k, t + 1, 2] - trunk[k, t, 2]) ** 2)
            else:
                q = light[a]
                grown = q * (1 + P[QH]) / (q + P[QH]) * climate[t]
                if o == 1:
                    base = inc[min(t, years - 1)] * 0.4 + inc[ab[a] - 1] * 0.6
                    L = base * P[E1] * av[a] * math.exp(-(age / P[TAU1]) ** P[GAM1]) * grown
                elif o == 2:
                    L = abase[a] * P[R2] * av[a] * math.exp(-age / P[TAU2]) * grown
                else:
                    L = abase[a] * P[R3] * av[a] * math.exp(-age / P[TAU3]) * grown
                if L < P[LMIN]:
                    L = max(L, P[SHORT] * P[LMIN])
                    low[a] += 1 if o > 1 else 0
            i = n
            n += 1
            gp[i] = al[a] if al[a] >= 0 else apu[a]
            ga[i], gj[i], gb[i], gl[i] = a, an[a], t, L
            if o > 0:
                w = P[WOB1] if o == 1 else P[WOB2]
                last = al[a]
                keep = 0.86
                gw[i] = (gw[last] * keep if last >= 0 else 0.0) + w * np.random.normal()
                gv[i] = (gv[last] * (0.97 if o == 1 else 0.9) if last >= 0 else 0.0) + w * np.random.normal()
            al[a] = i
            an[a] += 1
            # ---- and buds that break next year
            if o + 1 > orders or (o + 1 == 3 and t < years - P[LAST3]):
                continue
            if o == 0:
                m = max(1, int(P[NW] * min(1.25, max(0.6, (L / max(inc[max(0, t - 5):t + 1].mean(), 1e-3)) ** 0.5)) + P[NWSD] * np.random.normal() + 0.5))
                mi = P[NI] * L
                mi = int(mi) + (1 if np.random.random() < mi - int(mi) else 0)
                turn += 137.5 + 25 * np.random.normal()
                for s in range(m + mi):
                    if na >= acap - 1:
                        break
                    ao[na], apu[na], ap[na], ab[na] = 1, i, a, t + 1
                    if s < m:
                        ar[na] = turn + 360.0 * s / m + 0.22 * 360.0 / m * np.random.normal()
                        af[na], av[na] = 1.0 - 0.10 * np.random.random(), math.exp(P[VSD1] * max(-2.5, min(1.4, np.random.normal())))
                    else:
                        ar[na] = 360.0 * np.random.random()
                        af[na] = 0.15 + 0.75 * np.random.random()
                        av[na] = P[VI] * math.exp(1.2 * P[VSD1] * np.random.normal()) * (0.7 + 0.4 * af[na])
                    abeta[na] = 7.0 * np.random.normal()
                    na += 1
            else:
                if o == 1:
                    dens, end, lbr, beta, roll, vsd = P[DENS2], P[END2], P[LBR2], P[B2], P[ROLL2], P[VSD2]
                else:
                    dens, end, lbr, beta, roll, vsd = P[DENS3], P[END3], P[LBR3], P[B3], P[ROLL3], P[VSD2]
                e = end if L > lbr else end * (L / lbr) ** 2
                m = int(e) + (1 if np.random.random() < e - int(e) else 0)
                mi = dens * L
                mi = int(mi) + (1 if np.random.random() < mi - int(mi) else 0)
                side = 1.0 if np.random.random() < 0.5 else -1.0
                for s in range(m + mi):
                    if na >= acap - 1:
                        break
                    ao[na], apu[na], ap[na], ab[na] = o + 1, i, a, t + 1
                    if s < m:
                        af[na], av[na] = 1.0, math.exp(vsd * max(-2.5, min(1.3, np.random.normal())))
                    else:
                        af[na] = 0.2 + 0.7 * np.random.random()
                        av[na] = 0.75 * math.exp(vsd * max(-2.5, min(1.3, np.random.normal()))) * (0.6 + 0.4 * af[na])
                    if roll > 170:
                        ar[na] = 6.2832 * np.random.random()
                    else:
                        ar[na] = (0.0 if side > 0 else math.pi) + roll * math.pi / 180 * np.random.normal()
                    side = -side
                    abeta[na] = beta + P[B2SD] * np.random.normal()
                    abase[na] = L
                    na += 1
        if P[REI] > 0 and orders >= 2:       # sleeping buds of old wood
            for i in range(first_new):
                a = ga[i]
                if ao[a] != 1 or ad[a] != ALIVE or t - gb[i] < P[REIAGE] or na >= acap - 1:
                    continue
                q = light[a]
                if np.random.random() < P[REI] * gl[i] * min(1.0, q / P[QH]):
                    ao[na], apu[na], ap[na], ab[na] = 2, i, a, t + 1
                    af[na], av[na] = 0.1 + 0.9 * np.random.random(), math.exp(P[VSD2] * max(-2.5, min(1.3, np.random.normal())))
                    ar[na] = (0.0 if np.random.random() < 0.5 else math.pi) + 1.6 * P[ROLL2] * math.pi / 180 * np.random.normal()
                    abeta[na] = P[B2] + 1.5 * P[B2SD] * np.random.normal()
                    abase[na] = P[REIV]
                    na += 1
        _place(P, t, n, gp, ga, gj, gb, gl, gw, gv, ao, af, apu, ar, ab, abeta, X, D, psi, phi, trunk, taxis)
        for k in range(stems):
            if stem_axis[k] >= 0:
                ztop = max(ztop, X[al[stem_axis[k]], 2])
        # ---- the light in the finished crown of this year
        lad[:] = 0
        for i in range(n):
            a = ga[i]
            if ad[a] != ALIVE or t - gb[i] >= P[NY]:
                continue
            ix, iy, iz = int((X[i, 0] - 0.5 * D[i, 0] * gl[i] - org[0]) / h), int((X[i, 1] - 0.5 * D[i, 1] * gl[i] - org[1]) / h), int((X[i, 2] - 0.5 * D[i, 2] * gl[i] - org[2]) / h)
            if 0 <= ix < nx and 0 <= iy < ny and 0 <= iz < nz:
                m = 1.0
                if orders >= 3 and ao[a] == 2 and gb[i] < years - P[LAST3]:
                    m += P[IMP3]
                lad[ix, iy, iz] += P[LA] * gl[i] * iv * m
        if nbr.shape[0]:
            _neighbours(lad, nbr, org, h, share[t])
        _openness(lad, h, P[KEXT], Dir, W, opn, 9.0 / h)
        # ---- who starves
        for a in range(na):
            if ad[a] != ALIVE:
                continue
            i = al[a] if al[a] >= 0 else apu[a]
            if i < 0:
                ad[a] = t
                continue
            ix, iy, iz = int((X[i, 0] - org[0]) / h), int((X[i, 1] - org[1]) / h), int((X[i, 2] - org[2]) / h)
            q = opn[ix, iy, iz] if 0 <= ix < nx and 0 <= iy < ny and 0 <= iz < nz else 1.0
            if P[STAND] > 0:
                q *= math.exp(-P[STAND] * min(1.0, max(0.0, (ztop - 1.0) / 4)) * max(0.0, 1 - X[i, 2] / ztop) ** P[STANDP])
            light[a] = q
            o = ao[a]
            if o == 0:
                continue
            if ad[ap[a]] != ALIVE and ao[ap[a]] > 0:
                ad[a] = ad[ap[a]]
                continue
            if ab[a] > t:
                continue
            if q < P[QMIN] * (1.0 if o == 1 else 1.25):
                low[a] += 1
            elif low[a] > 0:
                low[a] -= 1
            if low[a] >= P[GRACE] * (1.5 if o == 1 else 1.0) + (2 if t - ab[a] < 3 else 0):
                ad[a] = t
            elif np.random.random() < (P[PD1] if o == 1 else P[PD2] + P[HAZ] * max(0.0, (t - ab[a]) / P[LIFE] - 1.0)):
                ad[a] = t
        for e in range(deaths.shape[0]):
            if int(deaths[e, 0]) == t:
                for a in range(na):
                    if ad[a] == ALIVE and ao[a] == 1 and al[a] >= 0 and deaths[e, 1] <= X[apu[a], 2] <= deaths[e, 2] and np.random.random() < deaths[e, 3]:
                        ad[a] = t
        for a in range(na):      # the shoots on what has died
            if ad[a] == ALIVE and ao[a] > 1 and ad[ap[a]] != ALIVE:
                ad[a] = ad[ap[a]]
        if t % 8 == 7 or t == years - 1:       # long dead side shoots have fallen: their pieces leave the arrays
            m = 0
            for i in range(n):
                a = ga[i]
                if ao[a] > 1 and ad[a] != ALIVE and t - ad[a] > P[DROP]:
                    move[i] = -1
                    al[a] = -1
                    continue
                move[i] = m
                if m != i:
                    gp[m] = move[gp[i]] if gp[i] >= 0 else -1
                    ga[m], gj[m], gb[m], gl[m], gw[m], gv[m], psi[m], phi[m] = a, gj[i], gb[i], gl[i], gw[i], gv[i], psi[i], phi[i]
                    for c in range(3):
                        X[m, c], D[m, c] = X[i, c], D[i, c]
                m += 1
            for a in range(na):
                if al[a] >= 0:
                    al[a] = move[al[a]]
                if apu[a] >= 0:
                    apu[a] = move[apu[a]]
            n = m
    return n, na, gp, ga, gj, gb, gl, X, D, ao, apu, af, ab, ad, av, al, an, ap, light, opn


class Skeleton:
    """A grown conifer as arrays: u_* its yearly pieces of wood, a_* its axes."""

    def __init__(s, P, seed, height, years, lean=(0.0, 0.0), sweep=0.10, fast=1.3, forks=(), neighbours=(), deaths=(), stop=None, width=None, cell=0.30, cap=2200000, acap=700000, rough=0.22):
        """lean: metres the top stands aside; sweep: metres the stem wanders; fast: >1, slower youth; forks: (share of the height, heading in degrees, share of the leader's
        growth): a second stem; stop: (share of the height) the leader died there and the two best branches took over is not modelled, a fork does it."""
        rng = np.random.default_rng(seed)
        t = np.arange(years + 1) / years
        curve = (1 - np.exp(-2.2 * t)) ** fast
        inc = np.diff(curve)
        ar = np.zeros(years)
        for i in range(1, years):
            ar[i] = 0.55 * ar[i - 1] + rng.normal() * 0.83
        inc = inc * np.exp(rough * ar)
        inc *= height / inc.sum()
        z = np.concatenate([[0], np.cumsum(inc)])
        climate = np.exp(0.12 * ar)
        ph = rng.random(6) * 6.283
        w = z / height
        path = np.stack([lean[0] * w ** 1.4 + sweep * (np.sin(3.1 * w + ph[0]) - math.sin(ph[0])) * w ** 0.5 + 0.35 * sweep * np.sin(9 * w + ph[1]) * w,
                         lean[1] * w ** 1.4 + sweep * (np.sin(2.7 * w + ph[2]) - math.sin(ph[2])) * w ** 0.5 + 0.35 * sweep * np.sin(8 * w + ph[3]) * w, z], 1)
        path[1:, :2] += np.cumsum(rng.normal(0, 0.010, (years, 2)), 0) * inc.mean() / 0.2
        stems, start, parent = [path], [0], [-1]
        for share, heading, rate in forks:
            y = int(np.searchsorted(z, share * height))
            a = math.radians(heading)
            d = z[y:] - z[y]
            off = 0.38 * (1 - np.exp(-d / 0.8)) + 0.05 * d       # leaves at an angle, then climbs beside the first
            q = path.copy()
            q[y:, 0] = path[y, 0] + (path[y:, 0] - path[y, 0]) + math.cos(a) * off
            q[y:, 1] = path[y, 1] + (path[y:, 1] - path[y, 1]) + math.sin(a) * off
            q[y:, 2] = path[y, 2] + d * rate
            path[y:, 0] -= math.cos(a) * 0.35 * off
            path[y:, 1] -= math.sin(a) * 0.35 * off
            stems.append(q)
            start.append(y)
            parent.append(0)
        r = width or max(2.5, 0.32 * height)
        org = np.array([min(0, lean[0]) - r, min(0, lean[1]) - r, -0.2 - cell])
        hi = np.array([max(0, lean[0]) + r, max(0, lean[1]) + r, height + 1.2])
        dims = tuple(int(v) for v in np.ceil((hi - org) / cell) + 1)
        nb = np.array(neighbours, float).reshape(-1, 6)
        ev = np.array(deaths, float).reshape(-1, 4)
        out = grow(P, seed, inc, np.array(stems), np.array(start), np.array(parent), years, cap, acap, cell, dims, org, nb, z[1:] / height, climate, ev)
        n, na = out[0], out[1]
        assert n < cap - 3 and na < acap - 2, ("the tree outgrew its arrays", n, na)
        s.P, s.years, s.height, s.n, s.na = P, years, height, n, na
        for name, a in zip("par axis num born len pos dir".split(), out[2:9]):
            setattr(s, "u_" + name, a[:n].copy())
        for name, a in zip("order unit frac born died vigour last count axis light".split(), out[9:19]):
            setattr(s, "a_" + name, a[:na].copy())
        s.open, s.org, s.cell = out[19], org, cell
        s.stems = stems
        s.age = years - 1 - s.u_born
        s.order = s.a_order[s.u_axis]
        s.alive = s.a_died[s.u_axis] == ALIVE
        s.gone = np.zeros(n, bool)

    def light_at(s, X):
        i = ((np.asarray(X) - s.org) / s.cell).astype(int)
        i = np.clip(i, 0, np.array(s.open.shape) - 1)
        return s.open[i[:, 0], i[:, 1], i[:, 2]]

    def green(s):
        """The pieces that carry needles."""
        return s.alive & (s.age < s.P[NY]) & ~s.gone

    def out_length(s):
        """Metres of the same axis beyond each piece's end."""
        o = np.zeros(s.n)
        for i in range(s.n - 1, -1, -1):
            p = s.u_par[i]
            if p >= 0 and s.u_axis[p] == s.u_axis[i]:
                o[p] = o[i] + s.u_len[i]
        return o
