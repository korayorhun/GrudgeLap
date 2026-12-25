"""The red barn, plank by plank: a gambrel barn of 16 x 11 m (or 18 x 12) on a field-stone footing. The ridge runs front to back (z), the big doors are at the front (+z), the number 33 at
the back (-z). Variants: a by the road (shingles, a patch of iron), b the Mormon Row form (tall middle with a shed either side, iron roof), c the larger one."""
import math
import numpy as np
from buildings_lib import *
from buildings_parts import *


def outline_at(pts):
    P = np.array(pts, float); return lambda x: np.interp(np.asarray(x, float), P[:, 0], P[:, 1])


def roof(b, pts, z0, z1, cover, share, rng_tone, patches=(), hood=0.0, moss=0.0, missing=0.006, deck=True, sheets_rust=None, iron_lift=None, rake_wear=0.5, expo=0.135, fine=True):
    """Slopes over a polyline of (x, y) from the left eave to the right eave, between z0 and z1. cover(i) -> 'shingle' or 'iron' for slope i. hood: how far the top slopes run out over the front as a hay hood."""
    n = len(pts) - 1; P = np.array(pts, float); peak = int(np.argmax(P[:, 1])); wood = WOOD(); rng = b.rng
    for i in range(n):
        left = i < peak; lo, hi = (P[i], P[i + 1]) if left else (P[i + 1], P[i]); L = float(np.linalg.norm(hi - lo)); up = V(*(hi - lo) / L, 0); eave = i in (0, n - 1); top = (i + 1 == peak) if left else (i == peak); ext = hood if top else 0.0
        za, zc = (z0, z1 + ext) if left else (z1 + ext, z0); f = Frame((lo[0], lo[1], za), (0, 0, 1 if left else -1), up); W = z1 - z0 + ext
        # the hood is a triangle: beyond the gable the slope starts higher and higher
        out = (lambda x: x - (z1 - z0)) if left else (lambda x: ext - x); foot = lambda x: np.clip(out(np.asarray(x, float)) / max(ext, 1e-6), 0, 1) * L * 0.62 if ext else 0 * np.asarray(x, float)
        if deck:
            m = int(L / 0.215); y = (np.arange(m) + 0.5) * L / m; o, s0, s1 = [], [], []
            for yy in y:
                e = W if not ext else (z1 - z0) + ext * min(yy / (L * 0.62), 1.0); s = 0.0 if left or not ext else ext * (1 - min(yy / (L * 0.62), 1.0)); a = (0.0 if left else s); c = (e if left else W); j = [a]
                while c - j[-1] > 0.05: j.append(min(j[-1] + rng.uniform(2.6, 4.6), c))
                for p, q in zip(j[:-1], j[1:]): o.append(f(0, yy, -0.013)); s0.append([p + 0.002] * 2); s1.append([q - 0.002] * 2)
            N = len(o); k = wood.by_kind(rng, N, brown=3, dark=2, grey=1); solids(b, "WoodGrey", np.array(o), f.x, f.z, W=L / m - rng.uniform(0.002, 0.012, N), T=0.024, s0=np.array(s0), s1=np.array(s1), ns=4, bevel=0.002, wob=0.002, strip=wood.strips(rng, k, 0.8), v0=0.0, tint=np.repeat(rng.uniform(0.55, 0.85, (N, 1)), 3, 1), back_tint=(0.75, 0.70, 0.62))
        lap = 0.06 if eave else 0.10; base = 0.004 if eave else 0.02
        if cover(i) == "shingle":
            tone = lambda x, y, f=f: rng_tone(f(x, y, 0)); shingles(b, "WoodGrey", f, W, L, wood, share, expo=expo, overhang=lap, tone=tone, missing=missing, base=base, wmin=0.09, wmax=0.25, t=(0, 0.16, 0.36, 0.60, 1.0) if fine else (0, 0.26, 0.60, 1.0), keep=(lambda x, y: y > foot(x) - 0.10) if ext else None)
        else:
            corrugated(b, "Iron", f, W, L, IRON_TEX, over=lap, keep=(lambda x, y: y > foot(x)) if ext else None, rust=lambda x, y, f=f: sheets_rust(f(np.array(x), np.array(y), 0)), lift=iron_lift, tone=lambda x, y, f=f: rng_tone(f(x, y, 0), iron=True))
        for (s, x0, x1, y0, y1, r) in patches:
            if s == i: corrugated(b, "Iron", Frame(f(x0, y0, 0.030), norm(f.x + rng.normal(0, 0.012) * f.y), f.y), x1 - x0, y1 - y0, IRON_TEX, over=0.0, rust=lambda x, y, r=r: r, lift=lambda x, y, k, j, g: (g.uniform(0, 0.10), g.uniform(0, 0.05), g.uniform(0, 0.02), 0))
        # rakes: the white boards along the gable edges, under the shingles' ends
        for zz, sg in ((z0 + 0.03, -1), (z1 - 0.03, 1)):
            if ext and sg > 0: continue
            a, c = V(lo[0], lo[1], zz) - f.z * 0.115, V(hi[0], hi[1], zz) - f.z * 0.115; j = [0.0]
            while L - j[-1] > 0.02: j.append(min(j[-1] + rng.uniform(2.4, 3.9), L))
            for p, q in zip(j[:-1], j[1:]): timbers(b, (a + (c - a) * p / L + V(0, 0, sg * 0.014))[None], (a + (c - a) * (q - 0.003) / L + V(0, 0, sg * 0.014))[None], 0.185, 0.024, up=(0, 0, sg), sheet=WHITE(), wear=rake_wear, mat="BoardsWhite", ns=8, wob=0.003)
        if ext:
            for sg in (0,): a = V(lo[0] * 1.0, lo[1], z1); a = V(*(lo + (hi - lo) * 0.02), z1 + 0.03) - f.z * 0.10; c = V(*(lo + (hi - lo) * 0.62), z1 + ext - 0.04) - f.z * 0.10; timbers(b, a[None], c[None], 0.17, 0.024, up=(0, 0, 1), sheet=WHITE(), wear=rake_wear + 0.1, mat="BoardsWhite", ns=8, wob=0.003); d = V(*(hi), z1 + ext - 0.03) - f.z * 0.10; timbers(b, c[None], d[None], 0.17, 0.024, up=(0, 0, 1), sheet=WHITE(), wear=rake_wear + 0.1, mat="BoardsWhite", ns=4, wob=0.002)
        # fascia and rafter tails at the eave
        if eave:
            ax = f.x; j = [0.0]
            while W - j[-1] > 0.02: j.append(min(j[-1] + rng.uniform(2.6, 4.4), W))
            for p, q in zip(j[:-1], j[1:]): timbers(b, f(p + 0.002, 0.015, -0.085)[None], f(q - 0.002, 0.015, -0.085)[None], 0.135, 0.022, up=-f.y, sheet=WHITE(), wear=rake_wear + 0.12, mat="BoardsWhite", ns=8, wob=0.004)
    # ridge: two saddle boards
    z_, h_ = V(P[peak, 0], P[peak, 1], 0), z1 + hood
    for left in (True, False):
        d = (P[peak - 1] if left else P[peak + 1]) - P[peak]; d = d / np.linalg.norm(d); nn = V(-d[1], d[0], 0) * (-1 if left else 1); nn = nn if nn[1] > 0 else -nn; j = [z0 - 0.02]
        while h_ + 0.02 - j[-1] > 0.05: j.append(min(j[-1] + rng.uniform(2.2, 3.9), h_ + 0.02))
        for p, q in zip(j[:-1], j[1:]): c = z_ + V(d[0], d[1], 0) * 0.075 + nn * 0.052; timbers(b, (c + V(0, 0, p + 0.002))[None], (c + V(0, 0, q - 0.002))[None], 0.165, 0.022, up=nn, share=dict(silver=3, grey=1), ns=8, wob=0.004)


IRON_COLS = 8
def IRON_TEX(rng, rust):
    w = SH("iron").wear; k = int(np.abs(w - np.clip(rust + rng.normal(0, 0.10), 0.02, 0.95)).argmin()); return (k / IRON_COLS, 1 / IRON_COLS, rng.choice((0.0, 0.61, 1.22)))


def barn_window(b, glass, f, x, y, w=0.80, h=0.72, broken=1, wear=0.5):
    window(b, f, x, y, w, h, WHITE(), glass=glass, kind="fixed", bars=(2, 2), wear=wear, trim=0.10, curtain="none", depth=0.10, broken=broken, trim_z=0.022)


def cupola(b, glass, x, y, z, s=1.3, h=1.05, wear=0.55):
    """A louvred box astride the ridge with a steep shingled hat."""
    wh = WHITE(); rng = b.rng
    for nm, (f, w) in sides(s, s).items():
        g = Frame(f.o + V(x, y, z), f.x, f.y);
        for sx in (0.055, s - 0.055): timbers(b, g(sx, -0.45, 0.012)[None], g(sx, h, 0.012)[None], 0.11, 0.024, up=g.z, sheet=wh, wear=wear, mat="BoardsWhite", ns=3)
        for yy, hh in ((h - 0.06, 0.12), (0.10, 0.12)): timbers(b, g(0.11, yy, 0.010)[None], g(s - 0.11, yy, 0.010)[None], hh, 0.022, up=g.z, sheet=wh, wear=wear, mat="BoardsWhite", ns=3)
        plank_wall(b, g, 0.02, s - 0.02, [(-0.50, 0.05, -0.012)], lambda v: 0 * v + 0.05, RED(), wear=lambda a, c: 0 * a + 0.5, battens=0, missing=0, broken=0, new=0)
        n = 9
        for i in range(n):
            if rng.random() < 0.06: continue
            yy = 0.20 + (h - 0.36) * i / (n - 1); a = f.x; up = norm(g.z * 0.72 + g.y * 0.69); timbers(b, g(0.10, yy, -0.035)[None], g(s - 0.10, yy + rng.normal(0, 0.004), -0.035)[None], 0.115, 0.012, up=up, sheet=wh, wear=wear + 0.15, mat="BoardsWhite", ns=2)
        grid(b, "Flat", g(*np.meshgrid([0.05, s - 0.05], [0.1, h - 0.05]), -0.16), np.zeros((2, 2, 2)), (0.012, 0.011, 0.010))
    o = 0.20; H = 0.95; hs = s / 2 + o; L = math.hypot(hs, H)
    for nm, (f, w) in sides(2 * hs, 2 * hs).items():
        g0 = Frame(f.o + V(x, y + h - 0.02, z), f.x, norm(f.y * H - f.z * hs)); half = lambda yy: hs * yy / L
        shingles(b, "WoodGrey", g0, 2 * hs, L, WOOD(), dict(silver=3, grey=2), expo=0.115, wmin=0.07, wmax=0.17, overhang=0.03, missing=0.01, keep=lambda xx, yy: (xx > half(yy) - 0.02) & (xx < 2 * hs - half(yy) + 0.02)); P = np.array([[g0(0, 0, -0.012), g0(2 * hs, 0, -0.012)], [g0(hs - 0.01, L, -0.012), g0(hs + 0.01, L, -0.012)]]); grid(b, "WoodGrey", P, [[[0.72, 0.1], [0.78, 0.1]], [[0.72, 0.4], [0.78, 0.4]]], (0.5, 0.45, 0.4), two=0.02)
        timbers(b, g0(0, 0.0, -0.05)[None], g0(2 * hs, 0.0, -0.05)[None], 0.10, 0.02, up=f.z, sheet=wh, wear=wear, mat="BoardsWhite", ns=3)
        c = V(x, y + h - 0.02 + H, z); a = g0(0, 0, 0.03); timbers(b, a[None], (c + V(0, 0.03, 0))[None], 0.09, 0.02, up=norm(f.y * 0.8 + f.z * 0.4 - f.x * 0.4), share=dict(silver=1), ns=3)
    top = y + h + H; F = Frame((x, top, z), (1, 0, 0), (0, 1, 0)); tube(b, "Flat", [F(0, -0.1), F(0.004, 0.5), F(0.012, 1.15)], [0.013, 0.011, 0.006], 7, tint=RUST); lathe(b, "Flat", Frame(F(0.006, 0.42), F.x, F.y), [(0, -0.045), (0.032, -0.032), (0.046, 0), (0.032, 0.032), (0, 0.045)], 12, tint=(0.30, 0.42, 0.44))


def ventilator(b, x, y, z, s=0.95):
    """A galvanised ridge ventilator with its rusted storm ring and dome."""
    f = Frame((x, y, z), (1, 0, 0), (0, 1, 0)); t = lambda r: 1.0
    prof = [(0.62, -0.35), (0.50, 0.02), (0.36, 0.42), (0.30, 0.62), (0.29, 0.98)]; lathe(b, "Iron", f, [(r * s, h * s) for r, h in prof], 28, uvm=5.44, dent=0.012, tint=(0.95, 0.93, 0.9)); lathe(b, "Iron", f, [(0.47 * s, 0.86 * s), (0.50 * s, 0.86 * s), (0.50 * s, 1.16 * s), (0.47 * s, 1.16 * s)], 28, uvm=5.44, dent=0.015, tint=(0.62, 0.42, 0.34)); lathe(b, "Iron", f, [(0.46 * s, 0.90 * s), (0.45 * s, 1.14 * s)][::-1], 28, uvm=5.44, tint=(0.4, 0.3, 0.25))
    lathe(b, "Iron", f, [(0.44 * s, 1.14 * s), (0.40 * s, 1.22 * s), (0.24 * s, 1.40 * s), (0.10 * s, 1.50 * s), (0.04 * s, 1.56 * s), (0.0, 1.57 * s)], 24, uvm=5.44, dent=0.012, tint=(0.85, 0.72, 0.62))
    for a in range(6): c, s_ = math.cos(a * math.pi / 3), math.sin(a * math.pi / 3); tube(b, "Flat", [f(c * 0.29 * s, 0.9 * s, s_ * 0.29 * s), f(c * 0.47 * s, 1.0 * s, s_ * 0.47 * s)], 0.008, 5, tint=RUST)
    tube(b, "Flat", [f(0, 1.5 * s), f(0.01, 2.0 * s)], [0.012, 0.004], 6, tint=RUST)


def lumber_pile(b, f, x, z, n=9, L=(1.6, 3.4)):
    """Old boards thrown down beside the wall."""
    rng = b.rng; a, c = [], []
    for i in range(n): l = rng.uniform(*L); yaw = rng.normal(0, 0.14); yy = 0.03 + 0.024 * (i // 3) + rng.uniform(0, 0.012); xx = x + rng.normal(0, 0.18); zz = z + rng.normal(0, 0.10) + (i % 3) * 0.17; d = V(math.cos(yaw), rng.normal(0, 0.008), math.sin(yaw)) * l / 2; m = f(xx, yy, zz); d = f.x * d[0] + f.y * d[1] + f.z * d[2]; a.append(m - d); c.append(m + d)
    timbers(b, np.array(a), np.array(c), rng.uniform(0.12, 0.24, n), 0.024, up=f.y + rng.normal(0, 0.03, 3), share=dict(silver=4, grey=2), ns=6, wob=0.005)


def leaning(b, f, x, n=3, h=(1.6, 3.0), z=0.45, share=dict(silver=3, grey=2)):
    rng = b.rng
    for i in range(n): L = rng.uniform(*h); lean = rng.uniform(0.75, 1.0) * z; xx = x + rng.normal(0, 0.22) + i * 0.13; a = f(xx, -0.03, lean + 0.05 * i); c = f(xx + rng.normal(0, 0.12), math.sqrt(max(L * L - lean * lean, 0.1)), 0.07 + 0.03 * i); timbers(b, a[None], c[None], rng.uniform(0.12, 0.2), 0.024, up=f.z, share=share, ns=6, wob=0.004)


def barrel(b, f, r=0.29, h=0.88, tint=(1, 1, 1), rust=0.75):
    """A steel drum: two rolled hoops, rims, dents."""
    k = int(np.abs(SH("iron").wear - rust).argmin()); m = b.mark(); lathe(b, "Iron", f, [(r - 0.02, h - 0.02), (r - 0.012, h), (r, h), (r, h - 0.02), (r - 0.004, h - 0.03), (r - 0.004, h * 0.70), (r + 0.006, h * 0.68), (r + 0.006, h * 0.655), (r - 0.004, h * 0.635), (r - 0.004, h * 0.36), (r + 0.006, h * 0.34), (r + 0.006, h * 0.32), (r - 0.004, h * 0.30), (r - 0.004, 0.03), (r, 0.02), (r, 0)][::-1], 30, dent=0.010, tint=tint); lathe(b, "Iron", f, [(0, h - 0.018), (r - 0.018, h - 0.018)][::-1], 30, tint=np.asarray(tint) * 0.9)
    for p in b.since(m): u = p["uv"]; p["uv"] = np.stack([(k + 0.04 + 0.92 * np.mod(u[:, 0] / (2 * math.pi * r) if u[:, 0].max() > 0 else u[:, 0], 1.0001)) / IRON_COLS, 1 - np.mod(p["pos"][:, 1], 3.9) / SHEET], -1)


def wagon_wheel(b, f, r=0.62, spokes=12):
    """An iron-tyred wagon wheel; the frame's z is its axle."""
    rng = b.rng; seg = 72; th = np.linspace(0, 2 * math.pi, seg + 1); wood = WOOD(); k = 6
    for (ri, ro, z, mat, tint) in ((r - 0.065, r - 0.008, 0.048, "WoodGrey", (0.9, 0.86, 0.8)), (r - 0.009, r, 0.052, "Flat", RUST)):
        ring = [(ri, -z / 2), (ro, -z / 2), (ro, z / 2), (ri, z / 2), (ri, -z / 2)]
        for (r0, z0), (r1, z1) in zip(ring[:-1], ring[1:]):
            R = np.array([[r0], [r1]]) * np.ones((1, seg + 1)); Z = np.array([[z0], [z1]]) * np.ones((1, seg + 1)); grid(b, mat, f(R * np.cos(th), R * np.sin(th), Z), np.stack([(k + 0.2 + np.array([[0.0], [0.25]]) * np.ones((1, seg + 1))) / 16, np.mod(th * r, 3.9)[None] / 4 * np.ones((2, 1))], -1), tint, flip=False)
    for i in range(spokes): a = 2 * math.pi * i / spokes + 0.1; d = f.x * math.cos(a) + f.y * math.sin(a); timbers(b, (f.o + d * 0.07)[None], (f.o + d * (r - 0.05))[None], 0.034, 0.030, up=f.z, share=dict(silver=1, grey=1), ns=2, bevel=0.009)
    lathe(b, "WoodGrey", Frame(f(0, 0, -0.11), f.x, f.z), [(0.0, 0), (0.055, 0), (0.075, 0.05), (0.085, 0.10), (0.075, 0.17), (0.055, 0.22), (0.0, 0.22)], 18, uvm=4, tint=(0.75, 0.7, 0.62))


def hay_bale(b, f, L=0.95, H=0.38, D=0.46):
    """A small square bale: a rough block with straws sticking out and two strings."""
    rng = b.rng; tint = np.array([0.42, 0.31, 0.13]);
    for ax, (sx, sy, sz, F) in enumerate(((L, H, D / 2, f), (L, H, D / 2, Frame(f.o, -f.x, f.y)), (D, H, L / 2, Frame(f.o, -f.z, f.y)), (D, H, L / 2, Frame(f.o, f.z, f.y)), (L, D, H / 2, Frame(f(0, H / 2, 0) - f.y * 0, f.x, -f.z)))):
        o = F.o if ax < 4 else f(0, H / 2, 0); G = Frame(o, F.x, F.y); X, Y = np.meshgrid(np.linspace(-sx / 2, sx / 2, 28), np.linspace(-sy / 2, sy / 2, 14) + (H / 2 if ax < 4 else 0)); e = np.clip(np.minimum(1 - np.abs(X) / (sx / 2), 1 - np.abs(Y - (H / 2 if ax < 4 else 0)) / (sy / 2)) / 0.12, 0, 1) ** 0.5
        Z = sz - 0.03 * (1 - e) + 0.012 * noise(np.stack([X / 0.02, Y / 0.05], -1), ax) * e; grid(b, "Flat", G(X, Y, Z), np.zeros(X.shape + (2,)), tint * (0.75 + 0.35 * noise(np.stack([X / 0.015, Y / 0.06], -1), ax + 9))[..., None])
    n = 260; u = rng.random((n, 3)) - 0.5; p = f(u[:, 0] * L, H / 2 + u[:, 1] * H, np.where(u[:, 2] > 0, D / 2, -D / 2)); d = norm(rng.standard_normal((n, 3)) + 0.5 * np.sign(u[:, 2])[:, None] * f.z); solids(b, "Flat", p - d * 0.02, d, norm(rng.standard_normal((n, 3))), L=rng.uniform(0.04, 0.14, n), W=0.003, T=0.0015, bevel=0.0002, tint=tint * rng.uniform(0.7, 1.5, (n, 1)), caps=(False, False))


def barn(variant="a"):
    V_ = dict(a=dict(w=16.0, d=11.0, h=8.0, seed=331, weather=(-0.33, -0.94), roof="shingle", num=(-4.95, 1), top="cupola", sheds=False), b=dict(w=16.0, d=11.0, h=8.0, seed=1916, weather=(0.92, 0.38), roof="iron", num=(2.0, 0), top="vent", sheds=True),
              c=dict(w=18.0, d=12.0, h=9.0, seed=77, weather=(-0.75, -0.67), roof="shingle", num=(-5.5, 1), top="cupola", sheds=False))[variant]
    b, glass = Build(V_["seed"]), Build(V_["seed"] + 1); rng = b.rng; w, d = V_["w"], V_["d"]; e = V_["h"] / 2; half = w / 2; foot_h = 0.42; wx, wz = V_["weather"]; T60, T25 = math.tan(math.radians(60)), math.tan(math.radians(25))
    if not V_["sheds"]:
        kin = half * 0.38; knee = e + kin * T60; ridge = knee + (half - kin) * T25; pts = [(-half - 0.50, e - 0.27), (-half + 0.35, e + 0.35 * T60), (-half + kin, knee), (0, ridge), (half - kin, knee), (half - 0.35, e + 0.35 * T60), (half + 0.50, e - 0.27)]; eaves = e + 0.22
        tiers = [(foot_h - 0.04, e + 0.10, 0.0), (e + 0.05, e + 4.05, 0.020), (e + 4.0, e + 8.0, 0.040)]
    else:
        m = 4.75; e2 = 5.75; kin = 1.75; knee = e2 + kin * T60 * 0.98; ridge = knee + (m - kin) * math.tan(math.radians(29)); eaves = 2.75
        pts_mid = [(-m - 0.42, e2 - 0.40), (-m + kin, knee), (0, ridge), (m - kin, knee), (m + 0.42, e2 - 0.40)]; tiers = [(foot_h - 0.04, 4.02, 0.0), (3.97, 7.95, 0.020), (7.90, 11.9, 0.040)]
    S = sides(w, d); red = RED(); sg = dict(front=(0, 1), back=(0, -1), right=(1, 0), left=(-1, 0))

    def wear_on(side):
        ex = max(0.0, sg[side][0] * wx + sg[side][1] * wz); sd = V_["seed"] + "front back right left".split().index(side) * 11
        def wear(x, y):
            x, y = np.asarray(x, float), np.asarray(y, float); zone = noise(np.stack([x / 3.6, y / 4.2], -1), sd); streak = noise(np.stack([x / 0.75, y / 6.0], -1), sd + 1); low = smooth(4.2, 0.5, y)
            return np.clip(0.07 + 0.36 * ex + 0.30 * zone * (0.6 + 0.5 * ex) + 0.13 * streak + (0.05 + 0.12 * ex) * low, 0.03, 1.0)
        return wear

    # ---- walls
    if not V_["sheds"]:
        line = outline_at([(p[0] + half, p[1] - 0.03) for p in pts]); gable = {"front": line, "back": line}
        dw = w * 0.36; dh = min(e * 0.86, 4.2); loft = (half - 0.85, half + 0.85, e + (knee - e) * 0.25, e + (knee - e) * 0.25 + 1.75); f, W = S["front"]
        plank_wall(b, f, 0, W, tiers, line, red, holes=[(half - dw / 2, half + dw / 2, 0, foot_h + dh), loft], wear=wear_on("front"))
        g, W = S["back"]; num = V_["num"]; hole_b = [(half + 3.9, half + 4.9, 1.45, 2.45), (half - 4.9, half - 3.9, 1.45, 2.45), (half - 0.45, half + 0.45, ridge - 2.35, ridge - 1.55)]
        plank_wall(b, g, 0, W, tiers, line, red, holes=hole_b, wear=wear_on("back"), fixed=(half - 2.0, 1, "Boards33"), missing=0.007)
        for h in hole_b[:2]: barn_window(b, glass, g, h[0], h[2], 1.0, 1.0, broken=int(rng.integers(0, 3)), wear=0.62)
        x0, x1, y0, y1 = hole_b[2]; louvre(b, g, x0, y0, x1 - x0, y1 - y0, 0.45)
        for nm in ("right", "left"):
            f2, W2 = S[nm]; hs = [(W2 * q - 0.45, W2 * q + 0.45, e * 0.55 - 0.38, e * 0.55 + 0.38) for q in (0.25, 0.75)]; plank_wall(b, f2, 0, W2, [(foot_h - 0.04, e + 0.6, 0.0)], lambda v: 0 * np.asarray(v, float) + eaves - 0.03, red, holes=hs, wear=wear_on(nm))
            for h in hs: barn_window(b, glass, f2, h[0], h[2], h[1] - h[0], h[3] - h[2], broken=int(rng.integers(0, 3)), wear=0.45 + 0.2 * rng.random())
        corners = [(-1, -1), (1, -1), (-1, 1), (1, 1)]; ctop = eaves - 0.02
        for cx, cz in corners:
            for ax in (0, 1):
                o = V(cx * (half + (0.036 if ax else -0.075)), 0, cz * (d / 2 + (0.036 if not ax else -0.052))); up = V(0, 0, cz) if not ax else V(cx, 0, 0); jy = foot_h - 0.03 + rng.uniform(2.2, 3.0); ex = max(0.0, (cx * wx if ax else cz * wz))
                for y0, y1 in ((foot_h - 0.03, jy), (jy + 0.004, ctop)): timbers(b, (o + V(0, y0, 0))[None], (o + V(0, y1, 0))[None], 0.15 if not ax else 0.125, 0.026, up=up, sheet=WHITE(), wear=0.35 + 0.35 * ex, mat="BoardsWhite", ns=9, wob=0.003, v0=y0)
    else:
        top_shed = lambda ax: np.interp(ax, [m, half + 0.45], [4.62, 2.62])      # the sheds' slope under the middle's eaves
        line = lambda x: np.where(np.abs(np.asarray(x, float) - half) <= m, outline_at([(p[0], p[1] - 0.03) for p in pts_mid])(np.asarray(x, float) - half), top_shed(np.abs(np.asarray(x, float) - half)) - 0.03)
        dw, dh = 3.3, 3.25; f, W = S["front"]; loft = (half - 0.8, half + 0.8, 6.2, 8.0); hf = [(half - dw / 2, half + dw / 2, 0, foot_h + dh), loft, (2.0, 3.05, 0, 2.15), (W - 2.75, W - 1.85, 1.25, 1.95)]
        plank_wall(b, f, 0, W, tiers, line, red, holes=hf, wear=wear_on("front")); barn_window(b, glass, f, *hf[3][::2], 0.9, 0.7, broken=2)
        barn_door(b, f, 2.0, 0.16, 1.05, 1.99, red, wear=0.5, z=0.03, brace="Z")
        g, W = S["back"]; plank_wall(b, g, 0, W, tiers, line, red, holes=[(half - 3.6, half - 2.7, 1.45, 2.3), (half + 2.7, half + 3.6, 1.45, 2.3)], wear=wear_on("back"), fixed=(half - 2.0, 1, "Boards33"))
        for q in (half - 3.6, half + 2.7): barn_window(b, glass, g, q, 1.45, 0.9, 0.85, broken=int(rng.integers(0, 3)))
        for nm in ("right", "left"):
            f2, W2 = S[nm]; hs = [(W2 * q - 0.45, W2 * q + 0.45, 1.15, 1.80) for q in (0.18, 0.5, 0.82)]; plank_wall(b, f2, 0, W2, [(foot_h - 0.04, 4.0, 0.0)], lambda v: 0 * np.asarray(v, float) + eaves + 0.02, red, holes=hs, wear=wear_on(nm))
            for h in hs: barn_window(b, glass, f2, h[0], h[2], 0.9, 0.65, broken=int(rng.integers(0, 3)), wear=0.55)
            cx = 1 if nm == "right" else -1; F = Frame((cx * m, 0, d / 2 if cx > 0 else -d / 2), (0, 0, -cx), (0, 1, 0)); plank_wall(b, F, 0, W2, [(4.5, 6.4, 0.0)], lambda v: 0 * np.asarray(v, float) + e2 + 0.02, red, wear=wear_on(nm))
        for cx, cz in [(-1, -1), (1, -1), (-1, 1), (1, 1)]:
            for xx, y0, y1 in ((half, foot_h - 0.03, eaves + 0.0), (m, 4.45, e2 - 0.02)):
                for ax in (0, 1): o = V(cx * (xx + (0.036 if ax else -0.075)), 0, cz * (d / 2 + ((0.036 + (0.02 if xx == m else 0)) if not ax else -0.052))); timbers(b, (o + V(0, y0, 0))[None], (o + V(0, y1, 0))[None], 0.15 if not ax else 0.125, 0.026, up=V(0, 0, cz) if not ax else V(cx, 0, 0), sheet=WHITE(), wear=0.5, mat="BoardsWhite", ns=6, wob=0.003, v0=0.1)

    # ---- the front's doors: two leaves on a track, one slid aside a little
    f, W = S["front"]; lw = dw / 2; slid = 0.75 if variant != "c" else 1.9; zt = 0.075; y0 = foot_h - 0.20
    barn_door(b, f, half - dw / 2 - (slid if variant != "b" else 0.15), y0, lw + 0.02, dh + 0.18, red, wear=wear_on("front")(np.array([half - 1.5]), np.array([2.0]))[0], z=zt); barn_door(b, f, half + 0.01 + (0.0 if variant != "b" else 0.95), y0, lw + 0.02, dh + 0.18, red, wear=0.35, z=zt + 0.01)
    ty = y0 + dh + 0.24; timbers(b, f(half - dw * 0.95, ty + 0.06, zt - 0.01)[None], f(half + dw * 0.95, ty + 0.075, zt - 0.01)[None], 0.16, 0.03, up=f.z, sheet=WHITE(), wear=0.5, mat="BoardsWhite", ns=8, wob=0.003); tube(b, "Flat", [f(half - dw * 0.94, ty, zt + 0.035), f(half, ty + 0.006, zt + 0.035), f(half + dw * 0.94, ty, zt + 0.035)], 0.02, 8, tint=RUST)
    for q in (half - dw / 2 - slid + 0.3, half - slid - 0.35, half + 0.3, half + lw - 0.3): box(b, "Flat", f, q, ty - 0.10, zt + 0.05, 0.06, 0.24, 0.010, tint=RUST); lathe(b, "Flat", Frame(f(q, ty + 0.03, zt + 0.02), f.x, f.z), [(0, 0), (0.045, 0), (0.045, 0.026), (0, 0.026)], 12, tint=np.array(RUST) * 0.8)
    for sx in (half - dw / 2 - 0.07, half + dw / 2 + 0.07): timbers(b, f(sx, foot_h - 0.1, 0.036)[None], f(sx, foot_h + dh + 0.05, 0.036)[None], 0.14, 0.024, up=f.z, sheet=WHITE(), wear=0.5, mat="BoardsWhite", ns=6)
    # hay door in the loft, on straps, ajar, with a little hood or the hay hood over it
    x0, x1, y0, y1 = loft
    for sx in (x0 - 0.06, x1 + 0.06): timbers(b, f(sx, y0 - 0.12, 0.058)[None], f(sx, y1 + 0.12, 0.058)[None], 0.12, 0.024, up=f.z, sheet=WHITE(), wear=0.55, mat="BoardsWhite", ns=4)
    for yy in (y0 - 0.06, y1 + 0.06): timbers(b, f(x0, yy, 0.058)[None], f(x1, yy, 0.058)[None], 0.12, 0.024, up=f.z, sheet=WHITE(), wear=0.55, mat="BoardsWhite", ns=4)
    lwid = (x1 - x0) / 2 - 0.01
    for k, (hx, sgn, ang) in enumerate(((x0, 1, 1.95 if variant != "b" else 0.05), (x1, -1, 0.10 if variant == "a" else 2.3))):
        ax = f.x * math.cos(ang) * sgn + f.z * math.sin(ang); fr = Frame(f(hx, y0, 0.05), ax * sgn, f.y) if sgn > 0 else Frame(f(hx, y0, 0.05) + ax * lwid, -ax, f.y); barn_door(b, fr, 0, 0.02, lwid, y1 - y0 - 0.03, red, wear=0.45, z=0.0, brace="Z")

    # ---- the frame, seen through doors, gaps and broken panes
    share = dict(brown=3, dark=2, grey=1); zs = np.linspace(-d / 2 + 0.14, d / 2 - 0.14, 5); post = 0.19; A, C = [], []; xs = (-half + 0.13, -half * 0.42, half * 0.42, half - 0.13)
    for z in zs:
        for x in xs: A.append((x, 0.05, z)); C.append((x, eaves - 0.1 if abs(x) > half * 0.6 else (e + 0.1 if not V_["sheds"] else 5.6), z))
        A.append((-half + 0.05, e - 0.25 if not V_["sheds"] else 2.5, z)); C.append((half - 0.05, e - 0.25 if not V_["sheds"] else 2.5, z))
    timbers(b, A, C, post, post, up=(0, 0, 1), share=share, ns=4, bevel=0.008); A, C = [], []
    for y in np.arange(foot_h + 0.10, (e if not V_["sheds"] else 2.6), 1.0): A += [(-half + 0.045, y, -d / 2 + 0.05), (half - 0.045, y, -d / 2 + 0.05)]; C += [(-half + 0.045, y, d / 2 - 0.05), (half - 0.045, y, d / 2 - 0.05)]
    ymax = ridge - 0.7; yy = foot_h + 0.10
    prof = outline_at(pts if not V_["sheds"] else [(-half - 0.45, 2.62), (-m - 0.01, 4.62)] + pts_mid[1:-1] + [(m + 0.01, 4.62), (half + 0.45, 2.62)]); X = np.linspace(-half, half, 801); PX = prof(X)
    while yy < ymax:
        ok = X[PX > yy + 0.1]
        if len(ok): A += [(ok[0] + 0.05, yy, zz) for zz in (-d / 2 + 0.045, d / 2 - 0.045)]; C += [(ok[-1] - 0.05, yy, zz) for zz in (-d / 2 + 0.045, d / 2 - 0.045)]
        yy += 1.0
    A, C = np.array(A), np.array(C); hole = (np.abs(A[:, 2] - (d / 2 - 0.045)) < 1e-6) & (A[:, 1] < foot_h + dh)      # the front girts stop at the doors
    A2 = A[hole].copy(); C2 = C[hole].copy(); C[hole] = np.stack([np.full(hole.sum(), -dw / 2), C[hole][:, 1], C[hole][:, 2]], -1); A2[:, 0] = dw / 2; timbers(b, np.concatenate([A, A2]), np.concatenate([C, C2]), 0.10, 0.05, up=(0, 0, 1), share=share, ns=4)
    fl = e - 0.10 if not V_["sheds"] else 3.55; wl = half if not V_["sheds"] else m; n = int(2 * wl / 0.24); xx = -wl + (np.arange(n) + 0.5) * 2 * wl / n; q = np.abs(xx) > 0; timbers(b, np.stack([xx, np.full(n, fl), np.full(n, -d / 2 + 0.05)], -1), np.stack([xx, np.full(n, fl), np.full(n, d / 2 - 0.05)], -1), 0.225, 0.03, up=(0, 1, 0), share=share, tint=(0.7, 0.66, 0.6), ns=3)
    P = pts if not V_["sheds"] else pts_mid; A, C = [], []
    for z in np.arange(-d / 2 + 0.35, d / 2 - 0.2, 0.75):
        for (xa, ya), (xb, yb) in zip(P[:-1], P[1:]): dv = np.array([xb - xa, yb - ya]) / math.hypot(xb - xa, yb - ya); nn = np.array([dv[1], -dv[0]]) * 0.105; A.append((xa + nn[0], ya + nn[1], z)); C.append((xb + nn[0], yb + nn[1], z))
    timbers(b, A, C, 0.05, 0.14, up=np.array([(-(c[1] - a[1]), c[0] - a[0], 0) for a, c in zip(A, C)]), share=share, ns=2)
    grid(b, "Soil", np.array([[(-half + 0.02, 0.04, zz), (half - 0.02, 0.04, zz)] for zz in (d / 2 - 0.02, -d / 2 + 0.02)]), [[(-half / 3, 0), (half / 3, 0)], [(-half / 3, d / 3), (half / 3, d / 3)]], (0.55, 0.50, 0.42))
    for i in range(7 if variant != "b" else 4): hay_bale(b, Frame((rng.uniform(-1.3, 1.3), fl + 0.02 + 0.38 * (i // 3), d / 2 - 0.9 - 0.5 * (i % 3) + rng.normal(0, 0.05)), norm(V(1, 0, rng.normal(0, 0.1))), (0, 1, 0)))

    # ---- roofs
    stain = lambda p, iron=False: roof_tone(p, V_["seed"], ridge, iron); gz0, gz1 = -d / 2 - 0.36, d / 2 + 0.36; share_s = dict(silver=5, grey=4, brown=0.25)
    if not V_["sheds"]:
        patch = [(1, 3.1, 5.6, 0.9, 3.35, 0.55), (4, 1.0, 2.9, 2.0, 4.2, 0.35)] if variant == "a" else [(1, 7.4, 9.9, 0.2, 2.6, 0.7), (3, 2.0, 3.9, 1.0, 3.1, 0.3)]
        roof(b, pts, gz0, gz1, lambda i: V_["roof"], share_s, stain, patches=patch, hood=1.15 if variant == "c" else 0.0, missing=0.008, fine=variant != "c")
        x0, x1, y0, y1 = loft
        if variant == "a": h = Frame(f(x0 - 0.22, y1 + 0.20, 0.72), f.x, norm(f.y * 0.35 - f.z)); shingles(b, "WoodGrey", h, x1 - x0 + 0.44, 0.74, WOOD(), share_s, expo=0.12, overhang=0.03); box(b, "WoodGrey", h, (x1 - x0 + 0.44) / 2, 0.37, -0.012, x1 - x0 + 0.42, 0.74, 0.022, WOOD(), 8); [timbers(b, f(q, y1 - 0.35, 0.05)[None], f(q, y1 + 0.22, 0.62)[None], 0.06, 0.05, up=f.x, sheet=WHITE(), wear=0.6, mat="BoardsWhite") for q in (x0 - 0.12, x1 + 0.12)]
    else:
        rust_at = lambda p: float(np.clip(0.30 + 0.38 * noise(np.array([p[0] / 3.1, p[2] / 2.4]), 5) + 0.12 * (p[0] * wx > 0), 0.03, 0.95)); lift = lambda x, y, k, i, g: (g.uniform(0.05, 0.28), 0, 0, 0) if g.random() < 0.05 else ((0, g.uniform(0.04, 0.2), 0, 0) if g.random() < 0.06 else (0, 0, g.uniform(0, 0.012), 0))
        roof(b, pts_mid, gz0, gz1, lambda i: "iron", share_s, stain, hood=1.35, sheets_rust=rust_at, iron_lift=lift)
        for cx in (-1, 1):
            hi, lo = V(cx * (m + 0.02), 4.62, 0), V(cx * (half + 0.45), 2.62, 0); L = np.linalg.norm(hi - lo); up = (hi - lo) / L; F = Frame(lo + V(0, 0, gz0 if cx < 0 else gz1), (0, 0, 1 if cx < 0 else -1), up); W = gz1 - gz0; k = int(L / 0.215); y = (np.arange(k) + 0.5) * L / k
            timbers(b, F(0 * y, y, -0.013), F(0 * y + W, y, -0.013), 0.205, 0.024, up=F.z, share=share, tint=(0.7, 0.66, 0.6), ns=6); shingles(b, "WoodGrey", F, W, L, WOOD(), share_s, overhang=0.05, tone=lambda x, y, F=F: stain(F(x, y, 0)), missing=0.02)
            corrugated(b, "Iron", Frame(F(1.2 if cx > 0 else 6.4, 0.2, 0.03), F.x, F.y), 2.44, 2.0, IRON_TEX, rust=lambda x, y: 0.6, lift=lift)
            for zz, s_ in ((gz0 + 0.03, -1), (gz1 - 0.03, 1)): a, c = lo + V(0, 0, zz) - F.z * 0.10, hi + V(0, 0, zz) - F.z * 0.10; timbers(b, a[None], c[None], 0.17, 0.024, up=(0, 0, s_), sheet=WHITE(), wear=0.6, mat="BoardsWhite", ns=8, wob=0.003)
            timbers(b, F(0, 0.015, -0.08)[None], F(W, 0.015, -0.08)[None], 0.13, 0.022, up=-F.y, sheet=WHITE(), wear=0.6, mat="BoardsWhite", ns=16, wob=0.005); n = 14; zz = np.linspace(0.3, W - 0.3, n); timbers(b, F(zz, 0 * zz + 0.05, -0.095), F(zz, 0 * zz + L, -0.095), 0.05, 0.13, up=F.z, share=share)
    if V_["top"] == "cupola": cupola(b, glass, 0, ridge + 0.10, 0.0, 1.35 if variant == "a" else 1.6, 1.05 if variant == "a" else 1.25)
    else: ventilator(b, 0, ridge + 0.05, 1.6); ventilator(b, 0, ridge + 0.05, -2.4)

    # ---- the ground
    for nm, (f2, W2) in S.items(): footing(b, Frame(f2(-0.04, 0, 0), f2.x, f2.y), W2 + 0.08, foot_h, back=0.3)
    loose = b.mark(); skirt(b, w + 0.1, d + 0.1, (0.45, 1.5), 0.08); litter(b, w, d, 420); g, W = S["back"]; r, WR = S["right"]; q, WL = S["left"]
    f, W = S["front"]; X, Y = np.meshgrid(np.linspace(half - dw / 2 - 0.2, half + dw / 2 + 0.2, 40), np.linspace(-0.2, 3.2, 24)); grid(b, "Soil", f(X, (foot_h - 0.10) * (1 - smooth(-0.2, 2.9, Y)) - 0.06 * smooth(2.0, 3.2, Y) + 0.03 * fbm(np.stack([X / 0.6, Y / 0.6], -1), 4), Y), np.stack([X / 3, Y / 3], -1), np.clip(0.85 + 0.2 * noise(np.stack([X, Y], -1), 3), 0, 1)[..., None] * np.ones(3), flip=False)       # the earth ramp to the doors
    if variant == "a": lumber_pile(b, g, 3.0, 0.40, 10); leaning(b, g, 12.6, 4); wagon_wheel(b, Frame(g(6.3, 0.60, 0.33), g.x, norm(g.y - 0.22 * g.z)), 0.62); barrel(b, Frame(r(1.1, 0.02, 0.62), norm(V(1, 0, 0.3)), (0, 1, 0))); leaning(b, r, 8.3, 3); barrel(b, Frame(r(1.75, 0.02, 0.75), norm(V(1, 0, -0.8)), (0, 1, 0)), rust=0.5)
    if variant == "b": lumber_pile(b, r, 4.0, 0.8, 9); leaning(b, r, 8.0, 3); barrel(b, Frame(f(5.2, 0.02, 0.6), norm(V(1, 0, 0.3)), (0, 1, 0))); wagon_wheel(b, Frame(f(13.9, 0.60, 0.30), f.x, norm(f.y - 0.2 * f.z)), 0.60)
    if variant == "c": lumber_pile(b, q, 7.6, 0.8, 9); leaning(b, q, 2.6, 4); barrel(b, Frame(q(10.2, 0.02, 0.62), norm(V(1, 0, 0.3)), (0, 1, 0)), rust=0.9); wagon_wheel(b, Frame(f(3.1, 0.60, 0.30), f.x, norm(f.y - 0.2 * f.z)), 0.62)
    slope = lie(variant) if variant == "a" else (lambda q: 0.0)
    for p in b.since(loose): p["pos"] = p["pos"] + slope(p["pos"])[:, None] * V(0, 1, 0) if variant == "a" else p["pos"]
    ground_dirt(b, base=slope)

    # ---- years of leaning: the ridge sags, the walls bow out at the eaves, the whole leans a little
    sag, lean = dict(a=(0.17, 0.0045), b=(0.10, -0.004), c=(0.20, 0.005))[variant]
    def settle(p):
        x, y, z = p[:, 0], p[:, 1], p[:, 2]; t = np.clip(z / (d / 2), -1.15, 1.15); hgt = smooth(e * 0.8, ridge, y); q = p.copy(); wall = smooth(0.4, e, y)
        q[:, 1] -= sag * (1 - np.minimum(t * t, 1.3)) * hgt + 0.035 * noise(np.stack([z / 2.7, x / 3.9], -1), 61) * hgt + 0.03 * noise(np.stack([x / 5.0, z / 6.0], -1), 62) * wall
        q[:, 0] += lean * y + 0.045 * np.sign(x) * np.clip(np.abs(x) / half, 0, 1) * wall * (1 - np.minimum(t * t, 1)) + 0.014 * noise(np.stack([z / 1.9, y / 2.6], -1), 63) * wall; q[:, 2] += 0.02 * noise(np.stack([x / 2.4, y / 2.2], -1), 64) * wall; return q
    b.warp(settle); glass.warp(settle); return b, glass, dict(name="barn_" + variant, replaces={"a": "Barn-33 (stunt route, the back with the 33 towards the road)", "b": "the barn at (561.5, 10.7)", "c": "the 18 x 12 barn at (-277.4, -377.7)"}[variant])


def lie(variant):
    """How far the ground lies above or below the barn's own zero, as a function of points of the mesh. The barn by the start stands across a bank: along its road side the ground runs from 0.4 m above the floor's level
    to 0.2 m below it, so that everything lying about there has to follow it. The two others stand on level ground."""
    import json, os
    from buildings_lib import OUT, drawn_ground
    p = [q for q in json.load(open(os.path.join(OUT, "..", "Data", "world.json")))["props"] if q["kind"] == "Barn"]["abc".index(variant)]; (x0, y0, zn), a, at = p["position"], math.radians(p["yaw"]), drawn_ground()
    return lambda q: at(x0 + q[:, 0] * math.cos(a) - q[:, 2] * math.sin(a), -zn + q[:, 0] * math.sin(a) + q[:, 2] * math.cos(a)) - y0


def louvre(b, f, x, y, w, h, wear):
    for sx in (x + 0.04, x + w - 0.04): timbers(b, f(sx, y - 0.05, 0.075)[None], f(sx, y + h + 0.05, 0.075)[None], 0.10, 0.024, up=f.z, sheet=WHITE(), wear=wear, mat="BoardsWhite", ns=3)
    for yy in (y, y + h): timbers(b, f(x, yy, 0.075)[None], f(x + w, yy, 0.075)[None], 0.10, 0.024, up=f.z, sheet=WHITE(), wear=wear, mat="BoardsWhite", ns=3)
    n = max(4, int(h / 0.085)); yy = y + 0.07 + (h - 0.14) * np.arange(n) / (n - 1); timbers(b, f(0 * yy + x + 0.02, yy, 0.035), f(0 * yy + x + w - 0.02, yy, 0.035), 0.10, 0.012, up=norm(f.z * 0.72 + f.y * 0.69), sheet=WHITE(), wear=wear + 0.1, mat="BoardsWhite", ns=2)
    grid(b, "Flat", f(*np.meshgrid([x, x + w], [y, y + h]), -0.03), np.zeros((2, 2, 2)), (0.014, 0.012, 0.011))


def roof_tone(p, seed, ridge, iron=False):
    """The slow colours of an old roof: darker wet bands, pale dry ones, streaks down the slope, lichen towards the shaded side."""
    p = np.asarray(p, float); x, y, z = p[..., 0], p[..., 1], p[..., 2]; big = noise(np.stack([z / 2.6, x / 3.4, y / 3.4], -1), seed + 70); run = noise(np.stack([z / 0.42, (y + np.abs(x)) / 5.5], -1), seed + 71); fine = noise(np.stack([z / 0.8, (y + np.abs(x)) / 0.9], -1), seed + 72)
    v = np.clip(0.86 + 0.13 * big + 0.09 * run + 0.05 * fine, 0.45, 1.05)[..., None]
    if iron: return v * np.ones(3)
    warm = np.clip(0.5 + 0.6 * noise(np.stack([z / 4.1, y / 2.9], -1), seed + 73), 0, 1)[..., None]; c = v * (np.array([1.0, 0.985, 0.97]) * (1 - warm) + np.array([0.93, 0.82, 0.70]) * warm); m = smooth(0.25, 0.75, noise(np.stack([z / 1.7, (y + np.abs(x)) / 1.4], -1), seed + 74) + 0.15 * fine)[..., None] * 0.55; return c * (1 - m) + c * np.array([0.72, 0.78, 0.50]) * m
