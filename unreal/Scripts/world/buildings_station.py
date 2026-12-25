"""The filling station of the late fifties and its two pumps. station(): 14 x 10 x 5 m of painted concrete blocks with a shop window, a service bay whose door stands half open, a timber-decked canopy
over the pumps on two posts, a cracked and oil-stained concrete apron and the GAS sign on its pole. pump("a"|"b"): old pumps on their concrete islands, origin on the ground under the pump.

The world's node of the shop is turned by 180 degrees and today's model has its shopfront on the far side from the road, while the pumps stand towards the road. The station is therefore worked with its
front at +z and turned half round at the end: in the file the front (glass, canopy, apron, sign) looks to -z, so that with the ORIGINAL position and yaw it faces its pumps and the road."""
import math
import numpy as np
from buildings_lib import *
from buildings_parts import *
from buildings_things import *
from buildings_barn import barrel, leaning, lumber_pile
from buildings_house import panel_door, bench, aerial, crack

RED = (0.62, 0.090, 0.065)          # on the white boards: the station's red
DARK = (0.055, 0.050, 0.044)


def surface(P, seed, x0, x1, z0, z1, nx, nz, y_wall, y_out):
    """The height of the concrete apron at P (N, 2) = (x, z): slabs that have settled each in its own way. Returns heights, slab numbers and the distances to the slab's edges."""
    P = np.asarray(P, float); u = np.clip((P[..., 0] - x0) / (x1 - x0) * nx, 0, nx - 1e-6); v = np.clip((P[..., 1] - z0) / (z1 - z0) * nz, 0, nz - 1e-6); i, j = u.astype(int), v.astype(int); h = noise(np.stack([i * 3.7 + 0.5, j * 5.3 + 0.5], -1), seed); tx = noise(np.stack([i * 2.9 + 0.5, j * 4.1 + 0.5], -1), seed + 1); tz = noise(np.stack([i * 5.1 + 0.5, j * 2.3 + 0.5], -1), seed + 2)
    base = y_wall + (y_out - y_wall) * smooth(0.0, 1.0, (P[..., 1] - z0) / (z1 - z0)); return base + 0.007 * h + 0.013 * tx * (u - i - 0.5) + 0.013 * tz * (v - j - 0.5) + 0.004 * noise(P / 0.9, seed + 3), i + nx * j, np.minimum(u - i, 1 - u + i) * (x1 - x0) / nx, np.minimum(v - j, 1 - v + j) * (z1 - z0) / nz


def apron(b, x0, x1, z0, z1, nx, nz, y_wall, y_out, oil, wear=(), seed=5, cell=0.055, cut=None):
    """Concrete slabs with open joints, broken edges, cracks, oil. oil: [(x, z, rx, rz, strength), ...]; wear: the same for rubber and dirt carried on by wheels."""
    rng = b.rng; sx, sz = (x1 - x0) / nx, (z1 - z0) / nz; H = lambda x, z: surface(np.stack([x, z], -1), seed, x0, x1, z0, z1, nx, nz, y_wall, y_out)[0]
    for i in range(nx):
        for j in range(nz):
            m, n = int(sx / cell), int(sz / cell); lat = lambda a, L, k: np.concatenate([[0.004, 0.012, 0.030], np.linspace(0.06, L - 0.06, k), [L - 0.030, L - 0.012, L - 0.004]]) + a; X, Z = np.meshgrid(lat(x0 + i * sx, sx, m), lat(z0 + j * sz, sz, n)); ex, ez = np.minimum(X - x0 - i * sx, x0 + (i + 1) * sx - X), np.minimum(Z - z0 - j * sz, z0 + (j + 1) * sz - Z); e = np.minimum(ex, ez)
            chip = np.clip(0.55 * noise(np.stack([X / 0.23, Z / 0.23], -1), seed + 30) + 0.5 * noise(np.stack([X / 0.07, Z / 0.07], -1), seed + 31) - 0.10, 0, 1); outer = (i == 0) * (X - x0 < 0.5) + (i == nx - 1) * (x1 - X < 0.5) + (j == nz - 1) * (z1 - Z < 0.5); lost = chip * smooth(0.16, 0.0, e) * (1 + 2.2 * (outer > 0)); Y = H(np.clip(X, x0 + i * sx + 0.001, x0 + (i + 1) * sx - 0.001), np.clip(Z, z0 + j * sz + 0.001, z0 + (j + 1) * sz - 0.001))
            Y = Y - 0.045 * smooth(0.012, 0.003, e) - 0.004 * smooth(0.04, 0.0, e) - 0.055 * np.clip(lost * 1.4, 0, 1); q = np.stack([X, Z], -1); tone = np.clip(rng.normal(1.0, 0.07), 0.86, 1.16) * (1.12 if rng.random() < 0.12 else 1.0)
            c = tone * (1 + 0.10 * noise(q / 2.6, seed + 6) + 0.10 * noise(q / 1.1, seed + 7) + 0.08 * noise(q / 0.33, seed + 8) + 0.05 * noise(q / 0.11, seed + 9)); c = c[..., None] * np.array([1.20, 1.11, 0.97]); dirt = np.clip(0.75 * smooth(0.16, 0.0, e) * (0.55 + 0.6 * noise(q / 0.3, seed + 10)) + 0.55 * smooth(0.25, 0.95, noise(q / 1.9, seed + 11) + 0.35 * noise(q / 0.4, seed + 12)) + 0.8 * np.clip(lost * 2, 0, 1), 0, 0.85)[..., None]; c = c * (1 - dirt) + c * np.array([0.72, 0.60, 0.46]) * dirt
            for (ox, oz, rx, rz, s) in oil: d = np.hypot((X - ox) / rx, (Z - oz) / rz) * (1 + 0.45 * noise(q / 0.28, seed + 13) + 0.3 * noise(q / 0.09, seed + 14)); a = s * np.maximum(smooth(1.0, 0.30, d) * 0.80, 0.45 * smooth(1.7, 0.7, d) * smooth(-0.2, 0.7, noise(q / 0.14, seed + 15))); c = c * (1 - a[..., None] * np.array([0.86, 0.87, 0.88]))
            for (ox, oz, rx, rz, s) in wear: d = np.hypot((X - ox) / rx, (Z - oz) / rz); a = s * smooth(1.1, 0.4, d) * np.clip(0.6 + 0.5 * noise(q / np.array([0.9, 0.16]), seed + 16), 0, 1); c = c * (1 - a[..., None] * np.array([0.40, 0.42, 0.44]))
            r = rng.random() * 5; grid(b, "Concrete", np.stack([X, Y, Z], -1), np.stack([X / 2 + r, Z / 2 + r * 1.7], -1), np.clip(c, 0.02, 1), flip=True)
    F = Frame((0, 0, 0), (1, 0, 0), (0, 0, -1)); n = 40; X, Z = np.meshgrid(np.linspace(x0 - 0.02, x1 + 0.02, n), np.linspace(z0, z1 + 0.02, n)); Y = H(X, Z) - 0.024 - 0.10 * (np.minimum.reduce([X - x0, x1 - X, z1 - Z]) < 0.05); grid(b, "Soil", np.stack([X, Y, Z], -1), np.stack([X / 3, Z / 3], -1), (0.62, 0.58, 0.52), flip=True)

    def ribbon(pts, w, tint, mat="Flat", lift=0.0022, rough=0.035):
        P = np.array(pts, float); L = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]); m = max(8, int(L[-1] / 0.035)); s = np.linspace(0, L[-1], m); q = np.stack([np.interp(s, L, P[:, 0]), np.interp(s, L, P[:, 1])], -1); r = rng.random() * 99; q = q + np.stack([rough * 1.6 * fbm((s / 0.30 + r)[:, None], seed + 3, 4), rough * 1.6 * fbm((s / 0.27 + r + 31)[:, None], seed + 4, 4)], -1); d = np.gradient(q, axis=0); d = d / np.linalg.norm(d, axis=1, keepdims=True); nn = np.stack([-d[:, 1], d[:, 0]], -1)
        hw = 0.5 * w * np.clip((0.75 + 0.6 * noise((s / 0.10 + r)[:, None], seed)) * smooth(0, 0.12, s) * smooth(L[-1], L[-1] - 0.12, s), 0.10, 1.7)[:, None]; A, C = q - nn * hw, q + nn * hw; grid(b, mat, np.stack([np.stack([A[:, 0], H(*A.T) + lift, A[:, 1]], -1), np.stack([C[:, 0], H(*C.T) + lift, C[:, 1]], -1)], 1), np.stack([np.stack([0 * s, s], -1), np.stack([0 * s + w, s], -1)], 1), tint, flip=False)
    for i in range(nx):
        for j in range(nz):
            if rng.random() < 0.30: continue
            a = lambda: (x0 + (i + rng.uniform(0.15, 0.85)) * sx, z0 + (j + rng.uniform(0.15, 0.85)) * sz); side = [(x0 + (i + rng.uniform(0.2, 0.8)) * sx, z0 + j * sz + 0.01), (x0 + (i + 1) * sx - 0.01, z0 + (j + rng.uniform(0.2, 0.8)) * sz), (x0 + (i + rng.uniform(0.2, 0.8)) * sx, z0 + (j + 1) * sz - 0.01), (x0 + i * sx + 0.01, z0 + (j + rng.uniform(0.2, 0.8)) * sz)]; k = rng.permutation(4); c = a()
            if cut and any(np.hypot(c[0] - o[0], c[1] - o[1]) < o[2] for o in cut): continue
            if rng.random() < 0.42: ribbon([side[k[0]], c, side[k[1]]], rng.uniform(0.030, 0.050), (0.018, 0.017, 0.017), lift=0.004, rough=0.05); continue      # filled with tar, long ago
            ribbon([side[k[0]], c, side[k[1]]], rng.uniform(0.006, 0.013), (0.055, 0.045, 0.036))
            if rng.random() < 0.5: ribbon([c, side[k[2]]], rng.uniform(0.004, 0.009), (0.06, 0.05, 0.04))
    return H


def canopy(b, zw, z1, hw, y0, posts, zp):
    """Flat canopy from the wall (z = zw) to z1, 2 hw wide: steel beams, joists and a painted board deck seen from below, a sheet-metal fascia with a red stripe, enamel lamps."""
    rng = b.rng; f = Frame((0, 0, 0), (1, 0, 0), (0, 1, 0)); y1 = y0 + 0.62; wh = WHITE(); steel = (0.78, 0.76, 0.70)
    for x in posts:                      # an I-beam on each post, from the wall to the outer edge
        g = Frame((x, y0 + 0.02, zw - 0.1), (0, 0, 1), (0, 1, 0)); L = z1 - zw - 0.02
        for yy, w, t in ((0.006, 0.14, 0.012), (0.214, 0.14, 0.012)): p = solids(b, "Enamel", g(0, yy, 0), g.x, g.y, L=L, W=w, T=t, ns=12, bevel=0.002, tint=steel, strip=(0.27, 0.30), v0=0.3)
        solids(b, "Enamel", g(0, 0.11, 0), g.x, g.z, L=L, W=0.20, T=0.010, ns=12, bevel=0.001, tint=steel, strip=(0.30, 0.35), v0=0.2)
    zz = np.arange(zw + 0.25, z1 - 0.10, 0.52); yj = y0 + 0.245 + 0.085; timbers(b, np.stack([0 * zz - hw + 0.04, 0 * zz + yj, zz], -1), np.stack([0 * zz + hw - 0.04, 0 * zz + yj + rng.normal(0, 0.004, len(zz)), zz], -1), 0.05, 0.17, up=(0, 1, 0), sheet=wh, wear=0.42, mat="BoardsWhite", ns=10, wob=0.003)
    n = int(2 * hw / 0.145); xx = -hw + 0.03 + (np.arange(n) + 0.5) * (2 * hw - 0.06) / n
    for q in range(n):
        j = [zw]
        while z1 - j[-1] > 0.1: j.append(min(j[-1] + rng.uniform(2.2, 4.2), z1 - 0.03))
        for p, e in zip(j[:-1], j[1:]): wet = noise(np.array([xx[q] / 1.4, (p + e) / 2.8]), 77); timbers(b, [(xx[q], y0 + 0.43 + rng.normal(0, 0.002), p + 0.002)], [(xx[q], y0 + 0.43 + rng.normal(0, 0.002), e - 0.002)], 0.140, 0.022, up=(0, -1, 0), sheet=wh, wear=float(np.clip(0.42 + 0.35 * wet, 0.1, 0.9)), mat="BoardsWhite", ns=4, tint=np.array([1.0, 0.97, 0.92]) * (1 - 0.18 * max(wet, 0)))
    X, Z = np.meshgrid(np.linspace(-hw + 0.01, hw - 0.01, 60), np.linspace(zw - 0.02, z1 - 0.01, 40)); grid(b, "Soil", np.stack([X, y1 - 0.10 + 0.012 * noise(np.stack([X / 1.1, Z / 1.1], -1), 8), Z], -1), np.stack([X / 3, Z / 3], -1), np.clip(0.78 + 0.18 * noise(np.stack([X / 0.8, Z / 0.8], -1), 9), 0.3, 1)[..., None] * np.array([0.95, 0.97, 1.05]), flip=True)
    faces = [(Frame((-hw, y0, z1), (1, 0, 0), (0, 1, 0)), 2 * hw), (Frame((hw, y0, z1), (0, 0, -1), (0, 1, 0)), z1 - zw), (Frame((-hw, y0, zw), (0, 0, 1), (0, 1, 0)), z1 - zw)]
    for k, (g, W) in enumerate(faces):   # sheets with lapped joints, the stripe painted across them
        m = max(1, int(round(W / 1.5))); e = np.linspace(0, W, m + 1)
        for i in range(m):
            tilt = rng.normal(0, 0.004); X, _ = np.meshgrid(np.linspace(e[i] - (0.012 if i else 0), e[i + 1] + (0.0 if i < m - 1 else 0), 14), [0, 1]); off = rng.random() * 9; col = 1 if rng.random() < 0.45 else 0; bump = lambda x, y: 0.006 * fbm(np.stack([x / 0.5 + off, y / 0.4], -1), b.seed + 9, 2) + tilt * (x - e[i]) + 0.0025 * (i % 2) + 0.016
            for ya, yb, cc, tn in ((-0.02, 0.17, col, 1.0), (0.17, 0.42, 2 + (rng.random() < 0.5), 1.0), (0.42, 0.62, col, 0.97)):
                Y = np.linspace(ya, yb, 4)[:, None] * np.ones((1, 14)); Xr = np.repeat(X[:1], 4, 0); p = grid(b, "Enamel", g(Xr, Y, bump(Xr, Y)), np.zeros((4, 14, 2)), np.array([1, 1, 1]) * tn); on_enamel(p, (Xr + off).ravel(), (0.62 - Y).ravel(), cc, 0.35 + 0.9 * (i % 3))
        q = np.linspace(-0.02, W + 0.02, int(W / 0.4)); P = np.stack([g(q, 0 * q + 0.635 + 0.003 * noise(q[:, None] / 0.7, 4), 0 * q - 0.055), g(q, 0 * q + 0.640 + 0.003 * noise(q[:, None] / 0.7, 4), 0 * q + 0.034), g(q, 0 * q + 0.600, 0 * q + 0.036)][::-1]); p = grid(b, "Enamel", P, np.zeros(P.shape[:2] + (2,)), (0.95, 0.95, 0.93)); on_enamel(p, np.tile(q, 3), np.repeat([0.04, 0.0, 0.09], len(q)), 1, 1.6)
        p = grid(b, "Flat", g(*np.meshgrid(np.linspace(0, W, 12), [0.0, 0.60]), -0.012), np.zeros((2, 12, 2)), (0.16, 0.14, 0.12), flip=True)
    for x in posts:                      # square steel posts on worn concrete feet, red below where the bumpers and brooms go
        g = Frame((x, 0.0, zp), (1, 0, 0), (0, 1, 0)); w = 0.095; shell(b, g, -w, w, 1.05, y0 + 0.03, -w, w, 0.014, col=1, v0=0.5, top=False, step=0.2, dent=0.002); shell(b, g, -w - 0.0006, w + 0.0006, 0.36, 1.05, -w - 0.0006, w + 0.0006, 0.014, col=3, v0=2.2, top=False, step=0.12, dent=0.003)
        for sx, sz in ((-1, -1), (1, -1), (1, 1), (-1, 1)): lathe(b, "Steel", Frame((x + sx * 0.14, 0.372, zp + sz * 0.14), (1, 0, 0), (0, 1, 0)), [(0.014, 0), (0.014, 0.012), (0.008, 0.013), (0.008, 0.04), (0, 0.04)], 6, tint=RUST)
        box(b, "Flat", g, 0, 0.366, 0, 0.36, 0.012, 0.36, tint=RUST); t = np.linspace(0, 1, 9); s = 0.26 - 0.015 * t; ch = lambda T: np.where(T > 0.92, (T - 0.92) / 0.08 * 0.03, 0.0)
        shell(b, g, -0.25, 0.25, -0.05, 0.36, -0.25, 0.25, 0.03, rt=0.025, mat="Concrete", tint=(0.90, 0.86, 0.79), dent=0.010, step=0.07, shade=lambda X, Y, Z: (1 - 0.45 * smooth(0.25, 0.02, Y) * (0.6 + 0.5 * noise(np.stack([X / 0.09, Y / 0.09, Z / 0.09], -1), 3)))[..., None] * np.ones(3))
    for x in (-hw * 0.64, 0.0, hw * 0.64):
        for z in (zw + 1.9, zw + 5.6): c = V(x, y0 + 0.25, z); tube(b, "Steel", [c, c + V(0, -0.20, 0)], 0.012, 8, tint=(0.35, 0.34, 0.32)); g = Frame(c + V(0.004, -0.36, 0), (1, 0, 0), (0, 1, 0)); lathe(b, "Enamel", g, [(0.21, 0.0), (0.205, 0.012), (0.12, 0.09), (0.05, 0.12), (0.045, 0.19), (0.0, 0.195)], 30, uvm=4, tint=(0.16, 0.26, 0.20)); lathe(b, "Enamel", g, [(0.0, 0.112), (0.05, 0.110), (0.118, 0.082), (0.203, 0.006), (0.21, 0.0)], 30, uvm=4); lathe(b, "Flat", g, [(0.0, 0.0), (0.028, 0.010), (0.040, 0.04), (0.032, 0.075), (0.016, 0.105)], 14, tint=(0.80, 0.78, 0.70))
    return y1


def sectional(b, glass, f, x0, x1, y_low, top, wear=0.35, tint=(1, 1, 1)):
    """An old wooden sectional door run half way up: four panels a section, the second row glazed; the upper sections lie under the ceiling on their rails."""
    wh = WHITE(); w = x1 - x0; h = 0.60; m = 4; y = y_low; k = 0; z = -0.11
    while y < top + 0.02:
        s = 0.075; yy = (y + s / 2 + 0.002, y + h - s / 2 - 0.002); bars(b, f, [(x0, yy[0], x1, yy[0]), (x0, yy[1], x1, yy[1])], s, 0.042, z, wear + 0.10 * (k == 0), tint, ns=8, wob=0.0025); e = np.linspace(x0 + s / 2, x1 - s / 2, m + 1); bars(b, f, [(q, y + s, q, y + h - s) for q in e], s, 0.040, z, wear, tint, ns=3)
        for a, c in zip(e[:-1], e[1:]):
            a, c = a + s / 2, c - s / 2
            if k == 1: bars(b, f, [((a + c) / 2, y + s, (a + c) / 2, y + h - s)], 0.022, 0.03, z, wear, tint, ns=2); pane(glass, f, a, (a + c) / 2, y + s, y + h - s, z, wave=0.006); pane(glass, f, (a + c) / 2, c, y + s, y + h - s, z, wave=0.006)
            else: bars(b, f, [((a + c) / 2, y + s - 0.005, (a + c) / 2, y + h - s + 0.005)], c - a + 0.01, 0.012, z - 0.006, wear + 0.05, tint, ns=3)
        y += h; k += 1
    tube(b, "Rubber", [f(x0 + 0.01, y_low - 0.012, z), f((x0 + x1) / 2, y_low - 0.018, z), f(x1 - 0.01, y_low - 0.012, z)], 0.016, 8, tint=(0.03, 0.03, 0.03)); box(b, "Flat", f, (x0 + x1) / 2, y_low + 0.17, z + 0.045, 0.20, 0.030, 0.018, tint=RUST); [box(b, "Flat", f, q, y_low + 0.17, z + 0.03, 0.03, 0.05, 0.03, tint=RUST) for q in ((x0 + x1) / 2 - 0.08, (x0 + x1) / 2 + 0.08)]
    for q in (x0 - 0.02, x1 + 0.02): box(b, "Steel", f, q, top / 2, z - 0.05, 0.05, top, 0.03, tint=(0.25, 0.22, 0.19)); tube(b, "Steel", [f(q, top - 0.3, z - 0.06), f(q, top + 0.05, z - 0.10), f(q, top + 0.25, z - 0.35), f(q, top + 0.28, z - 2.6)], 0.022, 6, tint=(0.25, 0.22, 0.19))


def steel_sash(b, glass, f, h, nx, ny, tint=(0.10, 0.16, 0.13), gone=(), z=-0.07, painted=()):
    """A factory window of rolled steel bars; gone: panes that are missing (some of them covered with board)."""
    x0, x1, y0, y1 = h; t = 0.028; X, Y = np.linspace(x0, x1, nx + 1), np.linspace(y0, y1, ny + 1)
    for i, x in enumerate(X): w = 0.045 if i in (0, nx) else t; box(b, "Enamel", f, x + (0.02 if i == 0 else -0.02 if i == nx else 0), (y0 + y1) / 2, z, w, y1 - y0, 0.035, tint=np.asarray(tint) / 0.6, uvm=4)
    for j, y in enumerate(Y): w = 0.045 if j in (0, ny) else t; box(b, "Enamel", f, (x0 + x1) / 2, y + (0.02 if j == 0 else -0.02 if j == ny else 0), z + 0.001, x1 - x0, w, 0.033, tint=np.asarray(tint) / 0.6, uvm=4)
    for i in range(nx):
        for j in range(ny):
            a = (X[i] + 0.014, X[i + 1] - 0.014, Y[j] + 0.014, Y[j + 1] - 0.014)
            if (i, j) in gone: box(b, "WoodGrey", f, (a[0] + a[1]) / 2, (a[2] + a[3]) / 2, z - 0.012, a[1] - a[0], a[3] - a[2], 0.012, WOOD(), 15, tint=(0.75, 0.68, 0.58)) if (i + j) % 2 else shards(glass, b, f, *a, z)
            elif (i, j) in painted: box(b, "Enamel", f, (a[0] + a[1]) / 2, (a[2] + a[3]) / 2, z - 0.004, a[1] - a[0], a[3] - a[2], 0.004, tint=(0.62, 0.72, 0.70), uvm=4)
            else: pane(glass, f, *a, z, wave=0.012, tilt=0.008)


def pop_machine(b, f, x, z):
    """An upright cooler of the fifties: red enamel, rounded shoulders, the plate on its door, a coin box, bottle rack at the foot."""
    g = Frame(f(x, 0, z), f.x, f.y); w = 0.41; shell(b, g, -w, w, 0.09, 1.78, -0.33, 0.30, 0.07, rt=0.068, col=2, v0=0.6, dent=0.004, step=0.09, shade=lambda X, Y, Z: (1 - 0.35 * smooth(0.5, 0.05, Y))[..., None] * np.ones(3)); box(b, "Flat", g, 0, 0.05, -0.02, 0.70, 0.10, 0.52, tint=(0.03, 0.03, 0.03))
    box(b, "Enamel", g, 0, 1.0, 0.315, 0.74, 1.46, 0.035, tint=(1, 1, 1), uvm=4, bevel=0.012)["uv"][:, 0] += 0.52; sign(b, g, "cold", -0.33, 0.58, 0.340, s=0.89, bow=0.002); box(b, "Steel", g, 0.345, 1.02, 0.35, 0.022, 0.26, 0.026, tint=(0.30, 0.29, 0.28), bevel=0.006); box(b, "Steel", g, 0.29, 1.62, 0.337, 0.10, 0.13, 0.012, tint=(0.22, 0.21, 0.20), bevel=0.003); box(b, "Flat", g, 0.29, 1.64, 0.345, 0.03, 0.006, 0.004, tint=(0.01, 0.01, 0.01))
    for i in range(5): box(b, "Flat", g, 0, 0.17 + 0.035 * i, 0.334, 0.60, 0.012, 0.006, tint=(0.05, 0.02, 0.02))


def ice_chest(b, f, x, z):
    """The ice box: white enamel, a sloping lid in two leaves, the hand-painted plate."""
    g = Frame(f(x, 0, z), f.x, f.y); shell(b, g, -0.52, 0.52, 0.06, 0.80, -0.32, 0.30, 0.03, col=1, v0=0.2, dent=0.004, step=0.09, shade=lambda X, Y, Z: (1 - 0.30 * smooth(0.45, 0.05, Y) * (0.6 + 0.5 * noise(np.stack([X / 0.12, Y / 0.3], -1), 2)))[..., None] * np.ones(3)); box(b, "Flat", g, 0, 0.03, 0, 0.94, 0.07, 0.52, tint=(0.05, 0.045, 0.04))
    for s in (-1, 1): G = Frame(g(s * 0.262, 0.83, -0.01), g.x, norm(g.y + 0.16 * g.z)); shell(b, G, -0.255, 0.255, -0.02, 0.055, -0.33, 0.33, 0.03, rt=0.02, col=1, v0=1.7, tint=(0.97, 0.97, 0.96), step=0.12); box(b, "Steel", G, 0, 0.035, 0.345, 0.12, 0.02, 0.03, tint=(0.5, 0.5, 0.48))
    sign(b, g, "ice", -0.42, 0.24, 0.303, s=0.75, bow=0.002)


def shop_inside(b, f, x0, x1, z0, z1, y0, y1, holes_front, F):
    """What can be made out behind the panes: shelves with tins and cartons, a counter with a till, boxes in the window. x0..x1, z0..z1 in the building's axes."""
    rng = b.rng; wall = np.array([0.66, 0.67, 0.55]); g = Frame((x0, 0, z0), (1, 0, 0), (0, 1, 0)); W, D = x1 - x0, z1 - z0; panel(b, "Flat", g, 0, W, y0, y1, 0.0, tint=wall, cell=1.0, shade=lambda x, y: (0.9 + 0.15 * noise(np.stack([x / 1.1, y / 0.9], -1), 3))[:, None] * np.ones(3)); panel(b, "Flat", Frame((x1, 0, z1), (0, 0, -1), (0, 1, 0)), 0, D, y0, y1, 0.0, tint=wall * 0.9, out=False, cell=1.5); panel(b, "Flat", Frame((x0, 0, z0), (0, 0, 1), (0, 1, 0)), 0, D, y0, y1, 0.0, tint=wall * 0.9, out=False, cell=1.5, holes=[(D - 3.2, D - 1.4, 1.2, 2.8)])
    panel(b, "Flat", F, x0 + 7, x1 + 7, y0, y1, -0.20, holes=holes_front, tint=wall, out=False, cell=1.5); X, Z = np.meshgrid(np.linspace(x0, x1, 15), np.linspace(z0, z1, 15)); grid(b, "Concrete", np.stack([X, 0 * X + y0, Z], -1), np.stack([X / 2, Z / 2], -1), np.where((np.floor(X / 0.5) + np.floor(Z / 0.5))[..., None] % 2 > 0, 0.62, 0.40) * np.array([1.0, 0.92, 0.82]), flip=True); grid(b, "Flat", np.stack([X, 0 * X + y1, Z], -1), np.zeros(X.shape + (2,)), (0.50, 0.49, 0.44))
    P, S, T = [], [], []; pal = np.array([(0.32, 0.04, 0.03), (0.46, 0.34, 0.06), (0.05, 0.09, 0.22), (0.42, 0.40, 0.34), (0.07, 0.17, 0.09), (0.40, 0.18, 0.05), (0.20, 0.13, 0.08), (0.50, 0.48, 0.44)]) * 1.35
    for yy in (0.10, 0.55, 0.98, 1.38, 1.76, 2.10): solids(b, "Flat", g(0.25, y0 + yy, 0.18), g.x, g.y, L=W - 0.5, W=0.34, T=0.022, tint=(0.22, 0.15, 0.09)); q = 0.35
    for xx in np.linspace(0.28, W - 0.28, 6): solids(b, "Flat", g(xx, y0, 0.18), g.y, g.x, L=2.25, W=0.34, T=0.025, tint=(0.20, 0.135, 0.08))
    for yy in (0.10, 0.55, 0.98, 1.38, 1.76, 2.10):
        q = 0.34
        while q < W - 0.5:
            w = rng.uniform(0.07, 0.24); h = min(rng.uniform(0.10, 0.34), 0.30 if yy > 1.0 else 0.38)
            if rng.random() < 0.80:
                t = pal[rng.integers(8)] * rng.uniform(0.6, 1.1)
                for r in range(rng.integers(1, 4)):
                    if q < W - 0.5: P.append((q + w / 2, y0 + yy + 0.012, 0.24 + rng.uniform(-0.05, 0.05))); S.append((w * 0.94, h, rng.uniform(0.10, 0.2))); T.append(t * rng.uniform(0.9, 1.1)); q += w
            else: q += w
    crates(b, g, P, S, np.array(T)); C = Frame((x0 + 2.4, y0, z1 - 2.6), (1, 0, 0), (0, 1, 0)); crates(b, C, [(1.6, 0, 0)], [(3.2, 0.92, 0.62)], (0.16, 0.10, 0.06), yaw=0.0); box(b, "Flat", C, 1.6, 0.94, 0, 3.34, 0.04, 0.72, tint=(0.10, 0.07, 0.05)); crates(b, C, [(0.7, 0.96, 0), (0.7, 1.16, -0.08), (2.6, 0.96, 0.05), (2.95, 0.96, 0.0), (1.7, 0.96, 0.1)], [(0.42, 0.20, 0.42), (0.36, 0.24, 0.16), (0.30, 0.26, 0.2), (0.2, 0.36, 0.2), (0.3, 0.05, 0.22)], [(0.10, 0.09, 0.08), (0.12, 0.11, 0.10), (0.42, 0.10, 0.05), (0.44, 0.38, 0.20), (0.50, 0.48, 0.42)], yaw=0.12)
    # in the window: tins of oil piled up, a tyre, cartons bleached by the sun
    zs = z1 - 0.42; yy = 0.78; box(b, "Flat", Frame(O3[0], (1, 0, 0), (0, 1, 0)), (x0 + 0.75 + x0 + 3.75) / 2, yy - 0.02, zs, 3.2, 0.03, 0.42, tint=(0.30, 0.22, 0.14)); q = [(x0 + 1.15 + 0.118 * i + 0.059 * r, yy + 0.142 * r, zs + 0.05) for r in range(5) for i in range(6 - r)]; cans(b, Frame(O3[0], (1, 0, 0), (0, 1, 0)), q, 0.055, 0.14, tints=((0.60, 0.42, 0.07), (0.44, 0.05, 0.035), (0.06, 0.10, 0.28)))
    tyre(b, Frame((x0 + 2.45, yy + 0.33, zs - 0.05), (1, 0, 0), norm((0, 0.28, 1))), 0.33, 0.17); crates(b, Frame(O3[0], (1, 0, 0), (0, 1, 0)), [(x0 + 3.1, yy, zs), (x0 + 3.45, yy, zs), (x0 + 3.2, yy + 0.24, zs)], [(0.30, 0.24, 0.2), (0.26, 0.34, 0.2), (0.3, 0.2, 0.18)], [(0.44, 0.40, 0.30), (0.36, 0.12, 0.07), (0.40, 0.38, 0.33)], yaw=0.15); q = [(x0 + 5.4 + 0.115 * i, 0.76, zs) for i in range(14)]; box(b, "Flat", Frame(O3[0], (1, 0, 0), (0, 1, 0)), x0 + 6.1, 0.745, zs, 2.3, 0.03, 0.36, tint=(0.30, 0.22, 0.14)); cans(b, Frame(O3[0], (1, 0, 0), (0, 1, 0)), [p for p in q if rng.random() < 0.8], 0.05, 0.16)
    for x in (x0 + 2.5, x0 + 6.0): c = V(x, y1, z1 - 2.2); tube(b, "Flat", [c, c + V(0, -0.5, 0)], 0.006, 5, tint=(0.05, 0.05, 0.05)); lathe(b, "Flat", Frame(c + V(0, -0.72, 0), (1, 0, 0), (0, 1, 0)), [(0, 0), (0.09, 0.02), (0.14, 0.09), (0.10, 0.18), (0.03, 0.22)], 18, tint=(0.70, 0.68, 0.60))


O3 = ((0, 0, 0), (1, 0, 0), (0, 1, 0))


def bay_inside(b, x0, x1, z0, z1, y0, y1, holes_front, F, holes_side):
    """The service bay: stained floor, work bench with a vice, tyres on a rack, drums, tins, a lamp on its lead."""
    rng = b.rng; g = Frame((x0, 0, z0), (1, 0, 0), (0, 1, 0)); W, D = x1 - x0, z1 - z0; low = lambda x, y: (np.array([0.62, 0.62, 0.56]) * (0.75 + 0.25 * smooth(0.6, 1.8, y))[:, None]) * (0.9 + 0.2 * noise(np.stack([x / 0.8, y / 0.7], -1), 5))[:, None]; panel(b, "PaintedBlock", g, 0, W, y0, y1, 0.0, uvm=8, cell=0.5, shade=low); panel(b, "PaintedBlock", Frame((x1, 0, z1), (0, 0, -1), (0, 1, 0)), 0, D, y0, y1, 0.0, out=False, uvm=8, cell=0.5, shade=low, holes=holes_side); panel(b, "PaintedBlock", Frame((x0, 0, z0), (0, 0, 1), (0, 1, 0)), 0, D, y0, y1, 0.0, out=False, uvm=8, cell=0.5, shade=low)
    for p in b.parts[-3:]: p["uv"][:, 0] = np.clip(np.mod(p["uv"][:, 0], 0.5), 0.0, 0.5) * 0 + 0.02 + 0.44 * tri(p["uv"][:, 0] * 2.2)
    panel(b, "Flat", F, x0 + 7, x1 + 7, y0, y1, -0.20, holes=holes_front, tint=(0.40, 0.40, 0.36), out=False, cell=1.5); X, Z = np.meshgrid(np.linspace(x0, x1, 40), np.linspace(z0, z1 + 0.22, 60)); q = np.stack([X, Z], -1); s = np.clip(0.55 + 0.35 * noise(q / 0.7, 8) + 0.2 * noise(q / 0.2, 9), 0.12, 1) * (1 - 0.6 * smooth(1.6, 0.3, np.hypot((X - 4.4) / 0.9, (Z - 1.5) / 1.6))); grid(b, "Concrete", np.stack([X, 0 * X + y0, Z], -1), q / 2, s[..., None] * np.array([0.75, 0.72, 0.68]), flip=True); grid(b, "Flat", np.stack([X[::8, ::8], 0 * X[::8, ::8] + y1, Z[::8, ::8]], -1), np.zeros(X[::8, ::8].shape + (2,)), (0.30, 0.29, 0.26))
    box(b, "WoodGrey", g, W / 2, y0 + 0.88, 0.36, W - 0.3, 0.06, 0.66, WOOD(), 13); [box(b, "WoodGrey", g, x, y0 + 0.43, 0.36, 0.09, 0.86, 0.6, WOOD(), 14) for x in (0.25, W / 2, W - 0.25)]; crates(b, g, [(rng.uniform(0.4, W - 0.4), y0 + 0.91, rng.uniform(0.2, 0.5)) for _ in range(12)], rng.uniform(0.07, 0.30, (12, 3)), np.array([(0.10, 0.10, 0.10), (0.30, 0.04, 0.03), (0.20, 0.20, 0.19), (0.38, 0.28, 0.06)])[rng.integers(4, size=12)], yaw=0.5)
    for yy in (1.75, 2.15): box(b, "WoodGrey", g, W / 2, y0 + yy, 0.14, W - 0.6, 0.03, 0.26, WOOD(), 12); cans(b, g, [(x, y0 + yy + 0.016, 0.14 + rng.normal(0, 0.03)) for x in np.arange(0.5, W - 0.5, 0.15) if rng.random() < 0.7], 0.055, 0.17)
    n = 11; hx = np.linspace(0.6, W - 0.6, n); solids(b, "Steel", g(hx, 0 * hx + y0 + 1.60, 0.03), -g.y, g.z, L=rng.uniform(0.15, 0.42, n), W=rng.uniform(0.02, 0.05, n), T=0.012, tint=(0.20, 0.20, 0.20)); tyre_stack(b, (x0 + 0.55, y0, z1 - 1.3), 4); tyre_stack(b, (x0 + 0.60, y0, z1 - 2.2), 3); [tyre(b, Frame((x1 - 0.28, y0 + 0.33 + 0.0, z1 - 1.0 - 0.24 * i), (0, 0, 1), norm((1, 0.10, 0))), 0.33, 0.18) for i in range(3)]; barrel(b, Frame((x1 - 0.5, y0, z0 + 1.6), (1, 0, 0.4), (0, 1, 0))); barrel(b, Frame((x1 - 0.55, y0, z0 + 2.4), (1, 0, -0.7), (0, 1, 0)), rust=0.35)
    c = V((x0 + x1) / 2 + 0.3, y1, 1.2); tube(b, "Flat", [c, c + V(0.02, -0.9, 0.0)], 0.007, 5, tint=(0.03, 0.03, 0.03)); g2 = Frame(c + V(0.02, -1.08, 0), (1, 0, 0), (0, 1, 0)); lathe(b, "Enamel", g2, [(0.17, 0.0), (0.16, 0.012), (0.09, 0.08), (0.035, 0.11), (0.03, 0.18), (0, 0.185)], 24, uvm=4, tint=(0.12, 0.2, 0.15)); lathe(b, "Enamel", g2, [(0, 0.10), (0.09, 0.075), (0.158, 0.006), (0.17, 0.0)], 24, uvm=4)


def pole_sign(b, p, lean=(0.012, -0.018), turn=75.0):
    """The sign by the road: GAS over the prices, both faces, in a rusted frame on a steel pole. It is turned across the road, as such signs are: the road passes in a bend from west to east, and with its faces
    15 degrees off east and west nearly all of the approach reads it; square to the shop front it would be seen edge-on until one stands before it."""
    c, s_ = math.cos(math.radians(turn)), math.sin(math.radians(turn)); f = Frame(p, (c, c * lean[0] - s_ * lean[1], s_), norm((-lean[0], 1, lean[1]))); r = 0.095; lathe(b, "Enamel", f, [(r, -0.2), (r, 0.5), (r, 1.5), (r, 3.0), (r, 5.1), (r * 0.98, 7.95)], 24, uvm=4, tint=(0.86, 0.85, 0.81)); part = b.parts[-1]; q = part["pos"]; on_enamel(part, np.arctan2(q[:, 2] - p[2], q[:, 0] - p[0]) * r + 1.5, np.clip(3.6 - np.mod(q[:, 1], 3.6), 0, 3.6), 1, 0.2); lathe(b, "Enamel", f, [(r * 0.98, 7.95), (r * 0.7, 8.0), (0, 8.02)], 24, uvm=4, tint=(0.6, 0.5, 0.4))
    shell(b, f, -0.36, 0.36, -0.15, 0.24, -0.36, 0.36, 0.05, rt=0.04, mat="Concrete", tint=(0.86, 0.82, 0.74), dent=0.012, step=0.08); lathe(b, "Steel", Frame(f(0, 0.24, 0), f.x, f.y), [(0.17, 0), (0.17, 0.018), (r, 0.020)], 24, tint=RUST)
    for name, yb, w, h in (("gas", 6.55, 2.8, 1.3), ("price", 5.20, 2.4, 1.3)):
        t = 0.115; shell(b, Frame(f(0, yb, 0), f.x, f.y), -w / 2 - 0.02, w / 2 + 0.02, -0.02, h + 0.02, -t, t, 0.012, col=1, v0=0.3, tint=(0.80, 0.76, 0.70), top=True, bottom=True, step=0.2, skip=lambda nx, nz: abs(nz) > 0.9)
        for sg in (1, -1): g = Frame(f(0, yb, 0), f.x * sg, f.y); sign(b, g, name, -w / 2, 0, t - 0.004, bow=0.012)
        for sg in (1, -1):                # the frame's angle iron round each face
            g = Frame(f(0, yb, 0), f.x * sg, f.y)
            for (ax, ay, bx, by) in ((-w / 2 - 0.02, -0.01, w / 2 + 0.02, -0.01), (-w / 2 - 0.02, h + 0.01, w / 2 + 0.02, h + 0.01), (-w / 2 - 0.01, 0, -w / 2 - 0.01, h), (w / 2 + 0.01, 0, w / 2 + 0.01, h)): solids(b, "Flat", g(ax, ay, t + 0.006), norm(g(bx, by) - g(ax, ay)), g.z, L=math.hypot(bx - ax, by - ay), W=0.035, T=0.012, ns=4, tint=np.array(RUST) * np.array([1.5, 1.6, 1.7]))
    for sg in (1, -1): a = Frame(f(0, 7.95, 0), f.x, f.y); t = np.linspace(0, math.pi * 0.62, 9); tube(b, "Steel", [a(0.0, 0.02, 0)] + [a(0.0, 0.10 + 0.30 * math.sin(s), sg * 0.62 * (1 - math.cos(s))) for s in t[1:]], 0.014, 7, tint=(0.25, 0.23, 0.21)); e = a(0.0, 0.10 + 0.30 * math.sin(t[-1]) - 0.03, sg * 0.62 * (1 - math.cos(t[-1]))); g = Frame(e, a.x, norm(a.y * 0.75 + a.z * sg * 0.45)); lathe(b, "Enamel", Frame(g(0, -0.17, 0), g.x, g.y), [(0.16, 0), (0.15, 0.012), (0.08, 0.09), (0.03, 0.12), (0.028, 0.18), (0, 0.185)], 24, uvm=4, tint=(0.14, 0.22, 0.17)); lathe(b, "Enamel", Frame(g(0, -0.17, 0), g.x, g.y), [(0, 0.10), (0.075, 0.08), (0.148, 0.006), (0.16, 0)], 24, uvm=4)
    tube(b, "Steel", [f(r + 0.02, 0.1, 0), f(r + 0.02, 5.1, 0)], 0.014, 7, tint=(0.35, 0.34, 0.32)); box(b, "Steel", f, r + 0.05, 1.45, 0, 0.09, 0.22, 0.16, tint=(0.33, 0.34, 0.33), bevel=0.006)


def station():
    b, glass = Build(1957), Build(1958); rng = b.rng; w, d, H, y0 = 14.0, 10.0, 5.0, 0.15; S = sides(w, d); F = S["front"][0]; hw, hd = w / 2, d / 2
    A, DO, B, BAY = (0.8, 3.8, 0.8, 3.0), (4.2, 5.2, 0.2, 3.0), (5.6, 8.0, 0.8, 3.0), (9.8, 13.0, 0.0, 3.4)
    holes = dict(front=[A, DO, B, BAY], right=[(2.0, 3.8, 1.6, 3.0), (5.8, 6.6, 0.2, 2.2), (7.6, 8.4, 0.2, 2.2)], left=[(6.8, 8.6, 1.2, 2.8), (1.6, 2.4, 2.0, 2.8)], back=[(5.0, 6.0, 0.2, 2.4), (1.6, 3.0, 2.2, 3.0), (9.0, 10.2, 2.0, 2.8)])

    def shade(nm):
        sd = 400 + "front back right left".split().index(nm) * 9
        def fn(x, y):
            p = np.stack([x, y], -1); v = 0.965 + 0.045 * noise(p / 1.9, sd) + 0.03 * noise(p / 0.4, sd + 1); run = smooth(0.15, 0.85, noise(np.stack([x / 0.17, y / 4.0], -1), sd + 2)) * smooth(2.4, 4.9, y) * 0.26; c = np.clip(v, 0.5, 1.0)[:, None] * (1 - run[:, None] * np.array([0.85, 1.0, 1.15]))
            for h in holes[nm]: m = smooth(0.05, 0.0, np.maximum(h[0] - x, x - h[1])) * smooth(h[2] - 1.0, h[2] - 0.02, y) * (y < h[2] + 0.01); c = c * (1 - (m * np.clip(0.5 + 0.8 * noise(np.stack([x / 0.10, y / 2.0], -1), sd + 5), 0, 1))[:, None] * np.array([0.22, 0.28, 0.34]))
            return c
        return fn
    for i, (nm, (f, W)) in enumerate(S.items()):
        block_wall(b, f, W, 0.0 if nm == "front" else 0.0, H, holes[nm], red_from=4.4, shade=shade(nm), uoff=1.7 * i); coping(b, f, W, H, off=3.1 * i)
        for h in holes[nm]: reveal(b, f, h, sill=h[2] > 0.25)
        for h in holes[nm]:               # concrete lintels and sills, painted over
            if h[2] > 0.25: G = Frame(f(0, h[2] - 0.03, 0.03), f.x, norm(f.y + 0.14 * f.z)); solids(b, "Concrete", G(h[0] - 0.05, 0, -0.06), f.x, G.y, L=h[1] - h[0] + 0.10, W=0.20, T=0.07, ns=6, bevel=0.006, wob=0.002, strip=(0.0, 0.1), tint=(1.0, 0.97, 0.90))
        # the inside of the parapet
        panel(b, "PaintedBlock", f, 0.2, W - 0.2, 4.60, H + 0.01, -0.21, out=False, tint=(0.55, 0.52, 0.48), uvm=8, cell=0.5); b.parts[-1]["uv"][:, 0] = 0.02 + 0.44 * tri(b.parts[-1]["uv"][:, 0] * 2.2)
    X, Z = np.meshgrid(np.linspace(-hw + 0.2, hw - 0.2, 70), np.linspace(-hd + 0.2, hd - 0.2, 50)); q = np.stack([X, Z], -1); pud = smooth(0.1, 0.7, noise(q / 2.3, 71)); grid(b, "Soil", np.stack([X, 4.68 + 0.02 * noise(q / 1.7, 70), Z], -1), q / 3, ((0.86 + 0.16 * noise(q / 0.6, 72)) * (1 - 0.35 * pud))[..., None] * np.array([0.92, 0.95, 1.05]), flip=True)
    for x, z, hh, r in ((-3.4, -2.6, 0.7, 0.05), (2.2, -3.4, 0.55, 0.04), (5.2, 0.4, 0.95, 0.085)): f0 = Frame((x, 4.66, z), (1, 0, 0), (0, 1, 0)); lathe(b, "Iron", f0, [(r + 0.06, 0), (r + 0.01, 0.06), (r, 0.07), (r, hh)], 18, uvm=5.44, tint=(0.8, 0.75, 0.7)); lathe(b, "Iron", f0, [(r * 0.8, hh + 0.03), (r * 1.9, hh + 0.05), (0, hh + 0.16)], 18, uvm=5.44, tint=(0.75, 0.62, 0.52))
    g = Frame((-1.2, 4.66, -1.4), (1, 0, 0.08), (0, 1, 0)); shell(b, g, -0.55, 0.55, 0.22, 1.12, -0.45, 0.45, 0.02, mat="Iron", tint=(0.92, 0.88, 0.82), uvm=5.44, dent=0.006); [box(b, "WoodGrey", g, 0, 0.11, zz, 1.2, 0.2, 0.09, WOOD(), 2) for zz in (-0.35, 0.35)]; [box(b, "Flat", g, 0, 0.32 + 0.07 * i, 0.452, 0.92, 0.012, 0.02, tint=(0.05, 0.05, 0.05)) for i in range(10)]; aerial(b, (-5.9, 5.35, -4.3), 2.1, 0.9)

    # ---- the shopfront: painted timber frames, plate glass
    for h, n in ((A, 2), (B, 2)):
        x0_, x1_, ya, yb = h; ya2 = ya + 0.02; z = -0.075; bars(b, F, [(x0_ + 0.04, ya2, x0_ + 0.04, yb), (x1_ - 0.04, ya2, x1_ - 0.04, yb)], 0.08, 0.10, z, 0.35, RED); bars(b, F, [(x0_ + 0.08, ya2 + 0.05, x1_ - 0.08, ya2 + 0.05), (x0_ + 0.08, yb - 0.035, x1_ - 0.08, yb - 0.035)], 0.09, 0.10, z, 0.5, RED); e = np.linspace(x0_ + 0.04, x1_ - 0.04, n + 1); tr = 2.42
        bars(b, F, [(x0_ + 0.08, tr, x1_ - 0.08, tr)], 0.06, 0.085, z, 0.35, RED); bars(b, F, [(q, ya2 + 0.09, q, yb - 0.07) for q in e[1:-1]], 0.07, 0.09, z, 0.35, RED)
        for p, q in zip(e[:-1], e[1:]): pane(glass, F, p + 0.03, q - 0.03, ya2 + 0.09, tr - 0.03, z, wave=0.0025, tilt=0.002, cell=0.12); m = (p + q) / 2; bars(b, F, [(m, tr + 0.03, m, yb - 0.07)], 0.028, 0.05, z, 0.35, RED, ns=2); pane(glass, F, p + 0.03, m, tr + 0.03, yb - 0.07, z, wave=0.006); pane(glass, F, m, q - 0.03, tr + 0.03, yb - 0.07, z, wave=0.006)
    crack(b, F, [(5.72, 1.0), (5.95, 1.28), (6.02, 1.62), (6.30, 1.88)], -0.071, 0.004, (0.35, 0.37, 0.36))
    for nm, x_, y_, sc, tn in (("oil", 1.02, 1.62, 0.42, 0.03), ("cold", 3.10, 1.66, 0.40, -0.04), ("tires", 5.80, 2.06, 0.62, 0.02), ("eggs", 6.98, 2.02, 0.68, -0.02)): sign(b, F, nm, x_, y_, -0.100, s=sc, turn=tn, bow=0.003)          # cards behind the glass
    n = 6; paper = np.array([(0.66, 0.62, 0.50), (0.62, 0.60, 0.55), (0.60, 0.42, 0.12), (0.64, 0.60, 0.48), (0.68, 0.66, 0.60), (0.50, 0.56, 0.60)]); solids(b, "Flat", F(np.array([1.55, 2.02, 2.62, 6.62, 7.62, 6.62]), np.array([1.70, 2.02, 1.90, 1.55, 1.50, 2.08]), -0.098), norm(F.y[None] + F.x[None] * rng.normal(0, 0.03, (n, 1))), F.z, L=np.array([0.36, 0.28, 0.34, 0.40, 0.30, 0.22]), W=np.array([0.27, 0.36, 0.25, 0.28, 0.22, 0.30]), T=0.001, tint=paper)
    panel_door(b, glass, F, DO[0] + 0.09, y0, 0.82, 2.12, tint=RED, wear=0.45, z=-0.075, case=RED, trim=0.085, trim_z=-0.02); bars(b, F, [(DO[0], 2.98, DO[1], 2.98)], 0.06, 0.09, -0.075, 0.4, RED); pane(glass, F, DO[0] + 0.05, DO[1] - 0.05, 2.45, 2.95, -0.075, wave=0.006); sign(b, F, "open", DO[0] + 0.24, 1.42, -0.045, s=0.92, turn=-0.05, bow=0.002); box(b, "Concrete", F, (DO[0] + DO[1]) / 2, 0.10, 0.10, 1.5, 0.12, 0.5, tint=(0.92, 0.88, 0.80), bevel=0.012, uvm=2.0)
    sectional(b, glass, F, BAY[0] + 0.02, BAY[1] - 0.02, 1.62, 3.40, wear=0.34)
    for q in (BAY[0] - 0.06, BAY[1] + 0.06): box(b, "Flat", F, q, 0.62, 0.02, 0.10, 1.2, 0.05, tint=(0.28, 0.20, 0.035), bevel=0.01)      # worn yellow guards
    shop_inside(b, F, -6.8, 2.3, -1.6, 4.8, y0, 3.9, [h for h in (A, DO, B)], F); bay_inside(b, 2.5, 6.8, -3.6, 4.8, y0 - 0.02, 4.1, [BAY], F, [(5.0 - 4.8 + 1.8, 5.0 - 4.8 + 3.6, 1.6, 3.0)])
    # ---- the other walls
    f, W = S["right"]; steel_sash(b, glass, f, holes["right"][0], 4, 3, gone=((2, 2), (0, 1)), painted=((1, 0), (3, 1)))
    for h in holes["right"][1:]: panel_door(b, glass, f, h[0] + 0.05, y0, 0.70, 1.98, tint=(0.30, 0.42, 0.36), wear=0.5, lights=False, z=-0.09, case=(0.30, 0.42, 0.36), trim=0.05, trim_z=-0.03)
    sign(b, f, "rest", 6.72, 2.36, 0.012, s=1.05, turn=0.02); gooseneck(b, f, 7.1, 2.95, reach=0.5); f, W = S["left"]; h = holes["left"][0]; steel_sash(b, glass, f, h, 4, 3, tint=(0.40, 0.055, 0.042)); steel_sash(b, glass, f, holes["left"][1], 2, 2, gone=((1, 1),)); meter(b, f, 5.6, 1.6, 5.3)
    f, W = S["back"]; h = holes["back"][0]; box(b, "Enamel", f, (h[0] + h[1]) / 2, 1.27, -0.10, 0.98, 2.24, 0.045, tint=(0.42, 0.50, 0.46), uvm=4)["uv"][:, 0] += 0.26; lathe(b, "Steel", Frame(f(h[1] - 0.10, 1.2, -0.08), f.x, f.z), [(0.03, 0), (0.028, 0.05), (0, 0.055)], 14, tint=(0.3, 0.27, 0.2)); steel_sash(b, glass, f, holes["back"][1], 4, 2, gone=((3, 1),), painted=((0, 0), (2, 1))); steel_sash(b, glass, f, holes["back"][2], 3, 2, painted=((1, 0),))
    for nm, x in (("back", 3.9), ("back", 11.6), ("left", 3.4)):     # scuppers and downpipes from the roof
        f, W = S[nm]; box(b, "Iron", f, x, 4.52, 0.10, 0.26, 0.24, 0.20, tint=(0.8, 0.7, 0.62), uvm=5.44); pts = [f(x, 4.42, 0.11), f(x, 4.2, 0.11), f(x, 0.40, 0.07), f(x + 0.05, 0.18, 0.28)]; g0 = tube(b, "Enamel", pts, 0.045, 12, uvm=4.0, tint=(0.9, 0.88, 0.82)); g0["uv"][:, 0] = 0.30 + np.mod(g0["uv"][:, 0], 0.15)
    f = F; sign(b, f, "store", 1.1, 3.30, 0.020, s=1.0, t=0.022, bow=0.008); sign(b, f, "service", 10.26, 3.55, 0.012, s=(2.0, 2.4)); sign(b, f, "oil", 8.42, 1.95, 0.012, s=1.0, turn=0.012); sign(b, f, "nosmoking", 5.24, 1.9, 0.012, s=0.62, crop=(0, 0, 1, 1)); sign(b, S["right"][0], "tires", 0.42, 2.0, 0.012, s=1.35, turn=-0.015)
    pop_machine(b, F, 8.52, 0.42)
    bench(b, Frame(F(2.1, 0.10, 0.02), F.x, F.y), 0.0, 0.05, L=1.7, wear=0.6, tint=(0.55, 0.65, 0.60)); ice_chest(b, F, 9.32, 0.44)

    # ---- the canopy, the apron
    y1 = canopy(b, hd, 12.9, 5.95, 4.30, (-3.15, 3.15), 11.1); oil = [(4.6, 12.4, 1.6, 1.0, 0.8), (4.2, 9.2, 1.5, 0.9, 0.95), (-4.4, 9.1, 1.7, 0.9, 0.9), (-4.7, 12.5, 1.5, 0.9, 0.75), (4.4, 6.3, 1.3, 1.6, 0.85), (0.3, 8.7, 0.8, 0.5, 0.6), (-1.3, 12.9, 0.5, 0.35, 0.7), (7.2, 9.6, 0.7, 0.45, 0.7), (-7.4, 13.1, 0.6, 0.4, 0.6), (2.2, 13.9, 0.45, 0.3, 0.6)]; wear = [(0.0, 9.1, 9.0, 0.42, 0.5), (0.0, 7.7, 9.0, 0.40, 0.45), (0.0, 12.2, 9.5, 0.40, 0.5), (0.0, 13.6, 9.5, 0.45, 0.45), (3.7, 7.5, 0.32, 3.0, 0.45), (5.2, 7.5, 0.32, 3.0, 0.45)]
    ax0, ax1, az1 = -9.6, 10.4, 15.6; HH = apron(b, ax0, ax1, hd - 0.02, az1, 6, 3, 0.135, 0.065, oil, wear, cut=[(-4.5, 10.85, 1.3), (4.5, 10.85, 1.3)]); m = b.mark(); skirt(b, ax1 - ax0 - 0.3, az1 - hd, (0.7, 2.4), 0.055, seed=3, step=0.2, inside=0.3, uvm=3.0, tint=(1.0, 0.97, 0.93))
    for p in b.since(m): p["pos"] = p["pos"] + V((ax0 + ax1) / 2, 0.0, (hd + az1) / 2)
    m = b.mark(); skirt(b, w + 0.1, d + 0.1, (0.5, 1.6), 0.05, seed=9); litter(b, w, d, 260, reach=1.2); litter(b, ax1 - ax0, az1 - hd, 260, reach=1.0, size=(0.015, 0.06)); lit = b.parts[-1]; lit["pos"] = lit["pos"] + V((ax0 + ax1) / 2, 0.0, (hd + az1) / 2); box(b, "Concrete", Frame(O3[0], (1, 0, 0), (0, 1, 0)), 0, 0.02, 0, w - 0.1, 0.2, d - 0.1, tint=(0.5, 0.5, 0.5), along="x")
    sx, sz = (ax1 - ax0) / 6, (az1 - hd) / 3; P = [(ax0 + sx * rng.integers(1, 6) + rng.normal(0, 0.012), None, hd + rng.uniform(0.3, az1 - hd - 0.1)) for _ in range(46)] + [(rng.uniform(ax0, ax1), None, hd + sz * rng.integers(1, 3) + rng.normal(0, 0.012)) for _ in range(40)]; P = np.array([(x, HH(np.array([x]), np.array([z]))[0] - 0.02, z) for x, _, z in P if noise(np.array([x / 2.1, z / 2.1]), 55) > -0.15 and abs(z - 9.0) > 0.7]); tufts(b, P, h=rng.uniform(0.05, 0.16, len(P)), n=9, spread=0.03); W_ = along_wall(rng, w, d, 120, 0.05, "blr"); tufts(b, W_, h=rng.uniform(0.12, 0.42, len(W_)), n=16, spread=0.07)
    e = [(x, 0.02, az1 + rng.uniform(-0.05, 0.4)) for x in rng.uniform(ax0, ax1, 70)] + [(ax0 - rng.uniform(0, 0.35), 0.02, z) for z in rng.uniform(hd, az1, 34)] + [(ax1 + rng.uniform(0, 0.35), 0.02, z) for z in rng.uniform(hd, az1, 34)]; tufts(b, e, h=rng.uniform(0.08, 0.30, len(e)), n=14, spread=0.06)

    # ---- what stands about
    pole_sign(b, (8.5, 0.0, 14.0)); f = F; tyre_stack(b, (6.62, 0.12, 5.45), 5); [tyre(b, Frame(V(7.25 + 0.02 * i, 0.33 + 0.03, 4.4 - 0.21 * i), (0, 0, 1), norm((1, 0.16, 0.02))), 0.33, 0.18) for i in range(3)]; barrel(b, Frame((2.35, 0.115, 11.9), (1, 0, 0.5), (0, 1, 0)), rust=0.22, tint=(0.55, 0.60, 0.68)); barrel(b, Frame((-hw - 0.55, 0.04, -3.9), (1, 0, 0.5), (0, 1, 0)), rust=0.7); barrel(b, Frame((-hw - 0.62, 0.04, -3.15), (1, 0, -0.5), (0, 1, 0)), rust=0.9); barrel(b, Frame((1.4, 0.04, -hd - 0.55), (1, 0, 0.1), (0, 1, 0)), rust=0.5)
    tyre_stack(b, (3.4, 0.03, -hd - 0.6), 4); tyre_stack(b, (4.15, 0.03, -hd - 0.75), 6); tyre_stack(b, (4.0, 0.03, -hd - 1.5), 2); lumber_pile(b, S["back"][0], 11.6, 0.8, 7); leaning(b, S["left"][0], 0.9, 3)
    # the air hose: a post with a reel at the apron's edge
    p = V(-8.7, 0.08, 7.2); tube(b, "Enamel", [p, p + V(0, 1.45, 0)], 0.045, 14, uvm=4, tint=(1, 1, 1))["uv"][:, 0] += 0.52; g = Frame(p + V(0, 1.12, 0.10), (1, 0, 0), (0, 1, 0)); [tube(b, "Rubber", [g(r * math.cos(t), r * math.sin(t) - 0.0, 0.02 + 0.03 * k) for t in np.linspace(0, 2 * math.pi, 30)], 0.012, 6, tint=(0.035, 0.034, 0.033), caps=False) for k, r in enumerate((0.20, 0.215, 0.195, 0.21))]; tube(b, "Rubber", [g(0.20, 0.0, 0.10), g(0.23, -0.5, 0.14), g(0.20, -0.98, 0.25), g(0.05, -1.03, 0.55), g(-0.25, -1.03, 0.70)], 0.012, 6, tint=(0.035, 0.034, 0.033)); sign(b, Frame(p + V(0, 0, 0.0), (1, 0, 0), (0, 1, 0)), "air", -0.20, 1.44, 0.03); sign(b, Frame(p + V(0, 0, 0.0), (-1, 0, 0), (0, 1, 0)), "air", -0.20, 1.44, 0.03)
    ground_dirt(b, mats=("PaintedBlock", "BoardsWhite"), height=0.45, amount=0.70, base=0.08)

    # ---- settled a little; then the half turn (see the module's text)
    def settle(p): q = p.copy(); x, y, z = p.T; q[:, 1] -= 0.05 * smooth(6.0, 12.9, z) * smooth(3.6, 4.3, y) * smooth(5.0, 1.0, np.abs(x - 6.4)) * (y < 5.2) * (np.abs(x) < 6.3); q[:, 1] += 0.010 * noise(np.stack([x / 3.1, z / 3.3], -1), 91) * smooth(1.0, 4.4, y); return q
    b.warp(settle); glass.warp(settle)
    for q in b.parts + glass.parts: q["pos"] = q["pos"] * V(-1, 1, -1); q["nrm"] = q["nrm"] * V(-1, 1, -1)
    return b, glass, dict(name="station", replaces="Shop-GAS (126.4, 454.3): original position and yaw; the front is at -z, towards the pumps and the road")


# ---- the pumps ---------------------------------------------------------------------------------------------------------------------

def island(b, tint_edge=(1.0, 0.72, 0.16), top=0.20):
    """The concrete kerb the pump stands on, 1.6 x 2.2 m, its edges once painted yellow."""
    def shade(X, Y, Z): e = np.stack([X / 0.13, Y / 0.09, Z / 0.13], -1); paint = smooth(-0.05, 0.12, noise(e, 5) + 0.5 * noise(e * 2.7, 6) + 0.15) * smooth(0.02, 0.07, Y); c = np.array([0.95, 0.91, 0.83]) * (1 + 0.10 * noise(e / 3, 7))[..., None]; c = c * (1 - 0.72 * paint[..., None]) + 0.72 * paint[..., None] * np.asarray(tint_edge); return c * (1 - 0.45 * smooth(0.10, 0.0, Y) * (0.7 + 0.4 * noise(e, 8)))[..., None]
    f = Frame(O3[0], (1, 0, 0), (0, 1, 0)); shell(b, f, -0.80, 0.80, -0.08, top, -1.10, 1.10, 0.16, rt=0.035, mat="Concrete", dent=0.010, step=0.035, shade=shade, top=False); X, Z = np.meshgrid(np.linspace(-0.79, 0.79, 60), np.linspace(-1.09, 1.09, 84)); r = 0.155; dx, dz = np.maximum(np.abs(X) - (0.765 - r), 0), np.maximum(np.abs(Z) - (1.065 - r), 0); m = np.hypot(dx, dz); s = np.where(m > r, r / np.maximum(m, 1e-9), 1.0); X = np.sign(X) * (np.minimum(np.abs(X), 0.765 - r) + dx * s); Z = np.sign(Z) * (np.minimum(np.abs(Z), 1.065 - r) + dz * s)
    q = np.stack([X, Z], -1); oil = smooth(0.75, 0.15, np.hypot((np.abs(X) - 0.55) / 0.35, (Z - 0.1) / 0.55) * (1 + 0.5 * noise(q / 0.12, 11))); c = np.array([0.93, 0.89, 0.81]) * (1 + 0.10 * noise(q / 0.4, 12) + 0.07 * noise(q / 0.08, 13))[..., None] * (1 - 0.62 * oil[..., None]) * (1 - 0.35 * smooth(0.45, 0.28, np.maximum(np.abs(X) / 1.1, np.abs(Z)))[..., None]); grid(b, "Concrete", np.stack([X, top + 0.0006 + 0.003 * noise(q / 0.3, 14), Z], -1), q / 2, np.clip(c, 0.02, 1), flip=True)
    ribs = [(-0.62, -0.35), (0.1, -0.05), (0.75, 0.22)]; crack(b, Frame((0, 0, 0), (1, 0, 0), (0, 0, -1)), [(x, -z) for x, z in [(-0.74, 0.62), (-0.2, 0.70), (0.3, 0.55), (0.74, 0.66)]], top + 0.0045, 0.006, (0.06, 0.05, 0.04)); tufts(b, [(-0.80, 0.0, 0.4), (-0.82, 0, -0.5), (0.81, 0, 0.8), (0.3, 0, 1.12), (-0.5, 0, 1.11), (0.80, 0, -0.9), (-0.3, 0, -1.12)], h=0.16, n=12, spread=0.05)


def nozzle(b, f):
    """A filling nozzle hung in its boot: f's x points along the spout (down), y away from the pump."""
    s = (0.34, 0.33, 0.31); tube(b, "Steel", [f(0.02, 0, 0), f(0.10, 0.004, 0), f(0.20, 0.0, 0), f(0.27, -0.03, 0)], [0.013, 0.0125, 0.012, 0.012], 10, tint=(0.42, 0.41, 0.39)); tube(b, "Steel", [f(0.04, 0.0, 0), f(-0.03, 0.006, 0), f(-0.10, 0.012, 0), f(-0.17, 0.03, 0)], [0.022, 0.028, 0.024, 0.017], 12, tint=s); tube(b, "Steel", [f(0.02, 0.03, 0), f(-0.02, 0.075, 0), f(-0.10, 0.085, 0), f(-0.165, 0.055, 0)], 0.006, 7, tint=s); tube(b, "Steel", [f(-0.03, 0.03, 0), f(-0.07, 0.058, 0), f(-0.13, 0.055, 0)], 0.005, 6, tint=(0.18, 0.17, 0.16))


def hose(b, pts, r=0.0145, n=60):
    """A black rubber hose through points, drawn with a smooth curve."""
    P = np.array(pts, float); t = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]); s = np.linspace(0, t[-1], n); Q = np.stack([np.interp(s, t, P[:, k]) for k in range(3)], -1)
    for _ in range(26): Q[1:-1] = 0.25 * Q[:-2] + 0.5 * Q[1:-1] + 0.25 * Q[2:]
    tube(b, "Rubber", Q, r, 10, tint=(0.040, 0.038, 0.036)); [tube(b, "Steel", [Q[a], Q[a + sg * 2]], r * 1.25, 12, tint=(0.36, 0.33, 0.27)) for a, sg in ((0, 1), (n - 1, -1))]


def dial(b, glass, f, w, h, name, depth=0.05, chrome=(0.60, 0.60, 0.58), s=None):
    """A sunk dial behind glass in a chromed frame; f's origin is the opening's lower left corner on the face."""
    for (x, y, nx, ny, L) in ((0, 0, 1, 0, h), (w, 0, -1, 0, h)): grid(b, "Flat", f(x, *np.meshgrid([0, -depth] if nx > 0 else [-depth, 0], [0, h])[::-1]), np.zeros((2, 2, 2)), (0.10, 0.10, 0.09))
    grid(b, "Flat", f(*np.meshgrid([0, w], [0, 1])[:1], 0.0, np.array([[0, 0], [-depth, -depth]])), np.zeros((2, 2, 2)), (0.12, 0.12, 0.11)); grid(b, "Flat", f(*np.meshgrid([0, w], [0, 1])[:1], h, np.array([[0, 0], [-depth, -depth]])), np.zeros((2, 2, 2)), (0.08, 0.08, 0.07), flip=True)
    S = SIGN[name]; k = (w / S[2], h / S[3]) if s is None else s; sign(b, f, name, (w - S[2] * k[0]) / 2, (h - S[3] * k[1]) / 2, -depth, s=k, bow=0.0); pane(glass, f, 0.0, w, 0.0, h, -0.010, wave=0.004, cell=0.08)
    r = 0.011; a = [(0, 0), (w, 0), (w, h), (0, h), (0, 0)]
    for (x, y), (u, v) in zip(a[:-1], a[1:]): tube(b, "Steel", [f(x, y, 0.003), f(u, v, 0.003)], r, 8, tint=chrome)


def pump(variant="a"):
    A = variant == "a"; b, glass = Build(1951 if A else 1962), Build(1952 if A else 1963); rng = b.rng; island(b, seed_tint := (1.0, 0.72, 0.16) if A else (0.95, 0.93, 0.88)); t = 0.20; f = Frame((0, t, 0), (1, 0, 0), (0, 1, 0)); low = lambda k: (lambda X, Y, Z: (1 - k * smooth(0.45, 0.02, Y) * (0.65 + 0.5 * noise(np.stack([X / 0.09, Y / 0.13, Z / 0.09], -1), 3)))[..., None] * np.array([1.0, 0.96, 0.90]))
    if A:            # a tall pump of about 1951: red side columns, cream front, the brand glass over the dial
        H = 1.66; D = 0.255
        for sx in (-1, 1): x0, x1 = sorted((sx * 0.235, sx * 0.375)); shell(b, f, x0, x1, 0.07, H - 0.05, -D, D, 0.050, rt=0.048, col=3, v0=1.1 + 0.6 * sx, dent=0.004, step=0.05, shade=low(0.42))
        side = lambda nx, nz: abs(nz) > 0.9; shell(b, f, -0.245, 0.245, 0.07, H, -D + 0.012, D - 0.012, 0.04, rt=0.038, col=1, v0=0.4, dent=0.003, step=0.05, skip=side, shade=low(0.35), tint=(1.0, 0.93, 0.78)); box(b, "Flat", f, 0, 0.035, 0, 0.70, 0.075, 0.46, tint=(0.030, 0.029, 0.028), bevel=0.008)
        for sg in (1, -1):
            g = Frame(f(0, 0, 0), f.x * sg, f.y); z = D - 0.012; W = 0.205; win = (-0.185, 0.185, 0.93, 1.33); top = (-0.205, 0.205, 1.40, 1.565); panel(b, "Enamel", g, -W, W, 0.07, H - 0.036, z, holes=[win, top], cell=0.05, tint=(1.0, 0.93, 0.78), bump=0.002, shade=lambda x, y: low(0.35)(x, y, 0 * x)); p = b.parts[-1]; q = (p["pos"] - f.o); on_enamel(p, (q[:, 0] * sg + 0.6), H - q[:, 1], 1, 0.5)
            dial(b, glass, Frame(g(win[0], win[2], z), g.x, g.y), win[1] - win[0], win[3] - win[2], "face" if sg > 0 else "face2"); G = Frame(g(top[0], top[2], z), g.x, g.y); dial(b, glass, G, 0.41, 0.165, "regular", depth=0.02)
            # the lower door: a raised sheet with its lock, a plate on it
            d = Frame(g(0, 0, z), g.x, g.y); shell(b, Frame(g(0, 0, z), g.x, g.y), -0.185, 0.185, 0.16, 0.83, -0.02, 0.011, 0.010, rt=0.0, col=1, v0=1.2, tint=(1.0, 0.93, 0.78), dent=0.003, step=0.06, bottom=True, shade=low(0.30)); lathe(b, "Steel", Frame(d(0.15, 0.50, 0.011), d.x, d.z), [(0.014, 0), (0.013, 0.006), (0.0, 0.007)], 12, tint=(0.45, 0.44, 0.40)); sign(b, d, "nosmoking", -0.13, 0.60, 0.016, s=0.48, bow=0.0)
            for q in (0.855, 0.885): box(b, "Steel", d, 0, q, 0.004, 0.38, 0.012, 0.012, tint=(0.55, 0.55, 0.52), bevel=0.003)
        box(b, "Enamel", f, 0, H + 0.004, 0, 0.40, 0.012, 0.36, tint=(0.95, 0.88, 0.74), uvm=4); sx = 1; bx = 0.375
        box(b, "Steel", f, bx + 0.035, 0.98, 0.02, 0.075, 0.17, 0.10, tint=(0.24, 0.22, 0.20), bevel=0.012); N = Frame(f(bx + 0.070, 1.13, 0.02), norm(-f.y + 0.18 * f.x), f.x); nozzle(b, N); lathe(b, "Steel", Frame(f(bx, 1.36, -0.08), f.y, f.x), [(0.034, 0), (0.034, 0.018), (0.020, 0.028), (0.018, 0.06), (0, 0.062)], 16, tint=(0.42, 0.40, 0.36)); e = N(-0.17, 0.03, 0); hose(b, [f(bx + 0.055, 1.36, -0.08), f(bx + 0.12, 1.30, -0.09), f(bx + 0.13, 0.95, -0.12), f(bx + 0.13, 0.40, -0.12), f(bx + 0.12, 0.08, -0.05), f(bx + 0.14, 0.10, 0.06), f(bx + 0.15, 0.50, 0.12), f(bx + 0.13, 1.05, 0.12), f(bx + 0.10, 1.30, 0.07), e])
    else:            # a squat pump of the sixties: white head with a wide dial, red skirt, bright metal corners
        H = 1.52; D = 0.265; w = 0.44; yb = 0.80; shell(b, f, -w, w, 0.07, yb, -D, D, 0.022, col=3, v0=0.3, dent=0.006, step=0.05, shade=low(0.45), top=False); side = lambda nx, nz: abs(nz) > 0.9; shell(b, f, -w, w, yb, H, -D, D, 0.022, rt=0.020, col=1, v0=2.0, dent=0.004, step=0.05, skip=side, shade=low(0.1)); box(b, "Flat", f, 0, 0.035, 0, 0.80, 0.075, 0.46, tint=(0.030, 0.029, 0.028), bevel=0.008)
        for sg in (1, -1):
            g = Frame(f(0, 0, 0), f.x * sg, f.y); W = w - 0.022; win = (-0.36, 0.10, 0.90, 1.24); pr = (0.16, 0.36, 0.98, 1.16); top = (-0.36, 0.36, 1.31, 1.455); panel(b, "Enamel", g, -W, W, yb, H - 0.018, D, holes=[win, pr, top], cell=0.05, bump=0.002); p = b.parts[-1]; q = (p["pos"] - f.o); on_enamel(p, q[:, 0] * sg + 0.6, H - q[:, 1], 1, 1.4)
            dial(b, glass, Frame(g(win[0], win[2], D), g.x, g.y), 0.46, 0.34, "face2" if sg > 0 else "face"); dial(b, glass, Frame(g(pr[0], pr[2], D), g.x, g.y), 0.20, 0.18, "premium", depth=0.03, s=(0.42, 0.42)); dial(b, glass, Frame(g(top[0], top[2], D), g.x, g.y), 0.72, 0.145, "service", depth=0.02)
            d = Frame(g(0, 0, D), g.x, g.y); box(b, "Steel", d, 0, yb, 0.004, 2 * w - 0.03, 0.022, 0.014, tint=(0.58, 0.58, 0.55), bevel=0.004); box(b, "Steel", d, 0, 0.12, 0.003, 2 * w - 0.05, 0.030, 0.010, tint=(0.40, 0.37, 0.33), bevel=0.003); shell(b, Frame(g(0, 0, D), g.x, g.y), -0.36, 0.36, 0.19, 0.74, -0.02, 0.009, 0.008, col=3, v0=1.5, dent=0.005, step=0.06, bottom=True, shade=low(0.35)); lathe(b, "Steel", Frame(d(0.31, 0.46, 0.009), d.x, d.z), [(0.014, 0), (0.013, 0.006), (0.0, 0.007)], 12, tint=(0.45, 0.44, 0.40))
            for q in (-w + 0.006, w - 0.006): box(b, "Steel", d, q, yb + (H - yb) / 2, 0.002, 0.022, H - yb - 0.02, 0.012, tint=(0.60, 0.60, 0.57), bevel=0.003)
        bx = w; box(b, "Steel", f, bx + 0.030, 0.92, 0.0, 0.065, 0.20, 0.12, tint=(0.30, 0.29, 0.27), bevel=0.012); N = Frame(f(bx + 0.060, 1.08, 0.0), norm(-f.y + 0.14 * f.x), f.x); nozzle(b, N); lathe(b, "Steel", Frame(f(bx, 1.30, -0.14), f.y, f.x), [(0.034, 0), (0.034, 0.018), (0.020, 0.028), (0.018, 0.05), (0, 0.052)], 16, tint=(0.42, 0.40, 0.36)); e = N(-0.17, 0.03, 0); hose(b, [f(bx + 0.045, 1.30, -0.14), f(bx + 0.09, 1.26, -0.15), f(bx + 0.10, 0.9, -0.17), f(bx + 0.10, 0.35, -0.15), f(bx + 0.11, 0.05, -0.02), f(bx + 0.12, 0.08, 0.10), f(bx + 0.12, 0.5, 0.14), f(bx + 0.11, 1.0, 0.12), f(bx + 0.08, 1.26, 0.05), e])
    lean = 0.010 if A else -0.007; fn = lambda p: p + np.stack([lean * np.clip(p[:, 1] - t, 0, 9), 0 * p[:, 0], 0.5 * lean * np.clip(p[:, 1] - t, 0, 9)], -1); b.warp(fn); glass.warp(fn)
    return b, glass, dict(name="pump_" + variant, replaces={"a": "Pump (130.88, 465.16)", "b": "Pump (121.93, 465.19)"}[variant])
