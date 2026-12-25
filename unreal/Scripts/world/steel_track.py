"""The roads' frames as the simulation builds them (physics/Track/TrackBuilder.cs, OriginalInspiredTrack.cs), so that the
structures stand exactly where the car meets them. Axes here are the export's (glTF): metres, x east, y up, z SOUTH.
Only the parts the structures need are ported: the start straight, the speed route up to the two underpasses and the
stunt route up to its bridge. `python steel_track.py` compares the frames with the world's export (Import/track.json)."""
import json, math, os
import numpy as np

HALF = 5.5
KERB_W, KERB_H, DECK_DEPTH = 0.45, 0.28, 1.2


def ease(t):
    t = min(max(t, 0.0), 1.0)
    return 0.5 - 0.5 * math.cos(math.pi * t)


def smooth(t):
    t = min(max(t, 0.0), 1.0)
    return t * t * (3 - 2 * t)


def share(u, r=0.25):
    peak = 1 / (1 - r)

    def rise(t):
        return peak * (0.5 * t - r / (2 * math.pi) * math.sin(math.pi * t / r)) if t < r else peak * (0.5 * r + (t - r))
    u = min(max(u, 0.0), 1.0)
    return rise(u) if u <= 0.5 else 1 - rise(1 - u)


class Path:
    """Turtle of the simulation's axes (x east, y up, z north); frames() hands them out in the export's."""

    def __init__(self, pos, heading):
        self.p = np.array(pos, float); self.h = heading; self.pitch = 0.0; self.bank = 0.0; self.d = 0.0
        self.o, self.t, self.n, self.l, self.s, self.k = [], [], [], [], [], []
        self.emit("Straight")

    @staticmethod
    def dir(h):
        return np.array([math.sin(h), 0.0, math.cos(h)])

    def direction(self):
        f = self.dir(self.h); return np.array([f[0] * math.cos(self.pitch), math.sin(self.pitch), f[2] * math.cos(self.pitch)])

    def add(self, t, n, l, kind):
        self.o.append(self.p.copy()); self.t.append(t); self.n.append(n); self.l.append(l); self.s.append(self.d); self.k.append(kind)

    def emit(self, kind):
        t = self.direction(); right = np.cross((0, 1, 0), self.dir(self.h)); n = np.cross(t, right); n /= np.linalg.norm(n)
        a = -self.bank; c, s = math.cos(a), math.sin(a)
        n = n * c + np.cross(t, n) * s + t * np.dot(t, n) * (1 - c)
        self.add(t, n, np.cross(n, t), kind)

    def move(self, q):
        e = q - self.p; self.d += np.linalg.norm(e); flat = math.hypot(e[0], e[2])
        if flat > 1e-5: self.pitch = math.atan2(e[1], flat)
        self.p = q

    def straight(self, length, dy=0.0):
        n = max(1, round(length)); a = self.p.copy(); f = self.dir(self.h)
        for i in range(1, n + 1):
            s = length * i / n; q = a + f * s; q[1] = a[1] + dy * ease(s / length); self.move(q); self.emit("Straight")
        self.pitch = 0.0; return self

    def curve(self, deg, radius, bank=0.0, dy=0.0, transition=0.0):
        ang = abs(math.radians(deg)); transition = min(max(transition, 0.0), ang * radius); length = ang * radius + transition
        n = max(2, round(length)); step = length / n; dh = math.radians(deg) / n; sg = math.copysign(1, deg); b0 = self.bank; y0 = self.p[1]
        e = min(25.0, length * 0.3)

        def spiral(at):
            return share(at / transition) if at < transition else share((length - at) / transition) if at > length - transition else 1.0
        for i in range(n):
            s = (i + 1) * step
            if transition > 0: dh = sg * 0.5 * (spiral(s - step) + spiral(s)) * step / radius; w = spiral(s)
            else: w = min(smooth(s / e), smooth((length - s) / e))
            self.bank = b0 + (sg * math.radians(bank) - b0) * w; self.h += dh / 2
            q = self.p + self.dir(self.h) * step
            q[1] = y0 + dy * ease(s / length) + (HALF * math.sin(abs(self.bank)) if transition > 0 else 0.0)
            self.h += dh / 2; self.move(q); self.emit("BankedCurve" if bank > 0 else "Curve")
        self.bank = 0.0; self.pitch = 0.0; return self

    def overpass(self, length, height):
        n = max(3, round(length)); a = self.p.copy(); f = self.dir(self.h)
        for i in range(1, n + 1):
            t = i / n; pr = ease(t / 0.34) if t < 0.34 else 1.0 if t < 0.66 else ease((1 - t) / 0.34)
            q = a + f * (length * t); q[1] = a[1] + height * pr; self.move(q); self.emit("Overpass")
        self.pitch = 0.0; return self

    def hill(self, length, height):
        n = max(2, round(length)); a = self.p.copy(); f = self.dir(self.h)
        for i in range(1, n + 1):
            s = length * i / n; q = a + f * s; q[1] = a[1] + height * 0.5 * (1 - math.cos(math.tau * s / length)); self.move(q)
            self.emit("Hill" if height >= 0 else "Dip")
        self.pitch = 0.0; return self

    def loop(self, radius, shift):
        f = self.dir(self.h); up = np.array([0.0, 1, 0]); r = np.cross(up, f); c = self.p + up * radius; circ = math.tau * radius
        n = max(8, round(circ))
        for i in range(1, n + 1):
            a = math.tau * i / n; rad = -up * math.cos(a) + f * math.sin(a); q = c + rad * radius + r * (shift * i / n)
            t = up * math.sin(a) + f * math.cos(a) + r * (shift / circ); t /= np.linalg.norm(t)
            self.d += np.linalg.norm(q - self.p); self.p = q; self.add(t, -rad, np.cross(-rad, t), "Loop")
        return self

    def ramp(self, length, kind, pitch):
        self.pitch = pitch; n = max(1, round(length)); st = length / n
        for _ in range(n): self.p = self.p + self.direction() * st; self.d += st; self.emit(kind)

    def drawbridge(self, up, deg, gap, down):
        a = math.radians(deg); self.ramp(up, "RampUp", a); self.ramp(gap, "Gap", 0.0)
        self.ramp(down, "RampDown", -math.asin(up * math.sin(a) / down)); self.pitch = 0.0; return self

    def frames(self):
        m = np.array([1, 1, -1.0])
        return dict(o=np.array(self.o) * m, t=np.array(self.t) * m, n=np.array(self.n) * m, l=np.array(self.l) * m, s=np.array(self.s), k=np.array(self.k))


def build():
    """Frames of the four paths by name: o origin, t tangent, n normal (away from the surface), l lateral (the driver's right), s distance, k kind."""
    final = Path((-175, 0, 0), math.radians(90)).straight(111).overpass(50, 1.0).straight(4)
    common = Path(final.p, final.h).straight(10).straight(74).straight(154, 10)
    hill = 65 * math.pi / 2
    speed = Path(common.p, common.h).straight(hill, -10).straight(161 - hill).straight(20)
    for a, r in ((85, 205), (65, 205), (41, 155), (10, 600), (31, 290)): speed.curve(a, r)
    speed.hill(150, 2.5).hill(140, 3).straight(10).hill(110, -4.5).straight(25).curve(5, 700).curve(18, 400).curve(-51, 150)
    stunt = Path(common.p, common.h).curve(90, 65, 0, -10).hill(60, 3).straight(10).curve(20, 300).straight(67).drawbridge(30, 7, 18, 34)
    stunt.straight(58).curve(95, 83).straight(40).straight(25).loop(15, 17.5).hill(60, 2).straight(60).curve(-35, 150).straight(40).straight(40)
    stunt.hill(110, -4.5).curve(-25, 150).straight(40).curve(-180, 62, 32, transition=100).curve(-50, 145).straight(6.5).overpass(90, 1.0).hill(120, 2).curve(35, 250)
    return {"Final": final.frames(), "Common": common.frames(), "Speed": speed.frames(), "Stunt": stunt.frames()}


def at(path, s):
    """The frame at a distance, interpolated as the simulation does."""
    S = path["s"]; i = int(np.clip(np.searchsorted(S, s) - 1, 0, len(S) - 2)); u = min(max((s - S[i]) / max(S[i + 1] - S[i], 1e-9), 0), 1)
    mix = lambda a: a[i] * (1 - u) + a[i + 1] * u
    t = mix(path["t"]); t /= np.linalg.norm(t); n = mix(path["n"]); n -= t * n.dot(t); n /= np.linalg.norm(n); l = np.cross(t, n)
    return mix(path["o"]), t, n, l


if __name__ == "__main__":
    P = build(); here = os.path.dirname(os.path.abspath(__file__))
    d = json.load(open(os.path.join(here, "..", "..", "Import", "track.json"), encoding="utf-8")); worst = {}
    for r in d["roads"]:
        p = P[r["path"]]
        if r["distance"] > p["s"][-1]: continue
        o, t, n, l = at(p, r["distance"]); e = np.linalg.norm(o - np.array(r["position"]))
        worst[r["path"]] = max(worst.get(r["path"], (0, 0)), (e, r["distance"]))
    for k, (e, s) in worst.items(): print(f"{k}: largest difference {e * 1000:.1f} mm at {s:.0f} m")
    f = P["Stunt"]; i = np.nonzero(f["k"] == "Loop")[0]; print("loop frames", i[0], i[-1], "s", f["s"][i[0]], f["s"][i[-1]], f["o"][i[0]], f["o"][i[-1]])
