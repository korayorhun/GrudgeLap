"""The bays the two fences are made of, how long each is, and how they follow each other along a line: rural_fences.py makes them, place.py lays them, built.py asks for their files.

A blind test found "the same broken fence bay" in four pictures of fourteen, and bays "at equal steps from edge to edge" (0.98): there were six sound ones and a single broken one, all three metres long. Now no bay
that catches the eye stands within SIGHT of its like, the sound ones come in shuffled decks, their lengths differ by up to a quarter, and long stretches simply stand."""
import math

try:
    import numpy as np
except ImportError:
    np = None         # the editor's own Python, which asks for the files' names only

# Metres from one support to the next. The game knows a bay by its foot and three metres (GlpRoadside.cpp, BayLong), and takes two ends within 60 cm for one post: nothing here may be longer than 3.5 m or shorter than 2.5.
LONG = {
    "fence_buck_1": 3.00, "fence_buck_2": 3.26, "fence_buck_3": 2.76, "fence_buck_4": 3.14, "fence_buck_5": 2.62, "fence_buck_6": 3.42, "fence_buck_7": 2.92, "fence_buck_8": 3.22,
    "fence_buck_9": 2.70, "fence_buck_10": 3.06, "fence_buck_11": 3.36, "fence_buck_12": 2.84, "fence_buck_13": 3.18, "fence_buck_14": 2.56, "fence_buck_15": 3.30, "fence_buck_16": 2.96,
    "fence_buck_spliced": 3.12, "fence_buck_wired": 2.94, "fence_buck_three": 3.26, "fence_buck_fallen": 3.00, "fence_buck_propped": 2.80, "fence_buck_new": 3.14, "fence_buck_doubled": 3.30, "fence_buck_crooked": 2.90,
    "fence_buck_tree": 3.06, "fence_buck_broken": 3.00, "fence_buck_broken_2": 3.10, "fence_buck_broken_3": 3.04, "fence_buck_broken_4": 3.30, "fence_buck_end": 3.00,
    # Of the wire fence's names the last digit counts: 2 and 4 stand on steel (GlpRoadside.cpp, bSteel).
    "fence_wire_1": 3.00, "fence_wire_2": 3.10, "fence_wire_3": 2.84, "fence_wire_4": 3.24, "fence_wire_5": 2.94, "fence_wire_6": 3.36, "fence_wire_7": 3.14, "fence_wire_8": 2.90,
    "fence_wire_9": 3.30, "fence_wire_10": 2.72, "fence_wire_11": 3.04, "fence_wire_12": 3.42, "fence_wire_13": 3.18, "fence_wire_14": 2.88, "fence_wire_15": 2.60, "fence_wire_16": 3.22,
    "fence_wire_17": 3.08, "fence_wire_18": 2.98, "fence_wire_19": 3.12, "fence_wire_22": 2.92,
    "fence_wire_broken": 3.00, "fence_wire_broken_2": 3.16, "fence_wire_broken_3": 3.30, "fence_wire_end": 3.00,
}
BUCK, WIRE = [k for k in LONG if k.startswith("fence_buck") and not k.endswith("end")], [k for k in LONG if k.startswith("fence_wire") and not k.endswith("end")]


def files(fence):
    """The meshes of a fence's table, in the order of its variant numbers."""
    return [f"fences/{name}.glb" for name in {"fence_buck": BUCK, "fence_wire": WIRE}[fence]]


# ---- how they follow each other ---------------------------------------------------------------------------------------------------

SIGHT = 330.0                 # metres between two bays of one eye-catching kind: farther off a snapped rail is two pixels
B, W = "fence_buck_", "fence_wire_"
SOUND = {"fence_buck": [[B + str(i) for i in range(1, 17)]],
         # A stretch of wire is of one time: old wood, steel with a wooden post now and then, or what was at hand.
         "fence_wire": [[W + str(i) for i in (1, 3, 5, 6, 10, 11, 19)], [W + str(i) for i in (2, 12, 22, 1, 2, 12, 22, 5)], [W + str(i) for i in (1, 2, 3, 5, 6, 12, 19, 22, 10, 9)]]}
# Every so many metres of fence one of these; more of them where the stretch is let go, none where it is kept.
ODD = {"fence_buck": (68.0, [(B + n,) for n in ("spliced", "wired", "three", "fallen", "propped", "new", "doubled", "crooked", "tree")]),
       "fence_wire": (44.0, [(W + str(i),) for i in (4, 9, 13, 14, 15, 16, 17, 18)])}
SLACK = {"fence_wire": (30.0, [(W + "7",), (W + "8",), (W + "15",), (W + "14", W + "7"), (W + "8", W + "16")])}
DOWN = {"fence_buck": (270.0, [(B + "broken",), (B + "broken_2", B + "broken_3"), (B + "broken_4",)]), "fence_wire": (190.0, [(W + "broken",), (W + "broken_2",), (W + "broken_3",)])}
# Where a drive goes through a line stands a cattle guard (rural_left.py), and the fence comes up to it on either side: the kind, from the guard to where the line ended, the bays.
MORE = (("fence_wire", (-646.05, -70.23), (-645.00, -78.43), (W + "5", W + "3", W + "15")), ("fence_buck", (-646.65, -65.57), (-648.35, -52.33), (B + "6", B + "11", B + "15", B + "8")))
OFF = {"fence_buck": (0.11, 0.030), "fence_wire": (0.035, 0.012)}       # how far a support stands off the line and how much lower than the ground says, metres (one in three more)


def noise(x, z, size, seed):
    """Smooth value noise over the country, 0..1, made of the place alone."""
    x, z = np.asarray(x, float) / size, np.asarray(z, float) / size
    i, j = np.floor(x), np.floor(z)
    u, v = x - i, z - j
    u, v = u * u * (3 - 2 * u), v * v * (3 - 2 * v)

    def at(a, b):
        q = np.sin(a * 127.1 + b * 311.7 + seed * 74.7) * 43758.5453
        return q - np.floor(q)
    return (at(i, j) * (1 - u) + at(i + 1, j) * u) * (1 - v) + (at(i, j + 1) * (1 - u) + at(i + 1, j + 1) * u) * v


def smooth(a, b, x):
    t = np.clip((np.asarray(x, float) - a) / (b - a), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


class Run:
    """One unbroken piece of fence: the line through the feet it had, and the lean its bays had across it."""

    def __init__(self, rows):
        yaw = np.radians(rows[:, 3])
        ends = rows[-1, [0, 2]] + np.array([math.cos(yaw[-1]), math.sin(yaw[-1])]) * rows[-1, 4] * 3.0
        self.line = np.vstack([rows[:, [0, 2]], ends])
        self.far = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(self.line, axis=0), axis=1))]
        self.leans = -rows[:, 5] * np.sin(yaw) + rows[:, 6] * np.cos(yaw)
        self.bays = []

    def at(self, s):
        return np.stack([np.interp(s, self.far, self.line[:, k]) for k in (0, 1)], -1)

    def starts(self):
        """Where each bay begins, metres along the line: their lengths, stretched by a hair so that they come out even."""
        s = np.r_[0.0, np.cumsum([LONG[b] for b in self.bays])]
        return s * self.far[-1] / s[-1]


def deck(rng, cards, last):
    """The cards in a new order, none of the last few again at once."""
    for _ in range(50):
        order = [cards[i] for i in rng.permutation(len(cards))]
        if not set(order[:3]) & set(last[-4:]) and all(a != b for a, b in zip(order, order[1:])):
            break
    return order


def lay(tables, height):
    """The two fences' tables anew: place.py's bays, all of one length, give the lines, the slopes and the leaning; which bay stands where and how long it is comes from here."""
    made = {}
    for seed, kind in ((9811, "fence_buck"), (9812, "fence_wire")):
        rng = np.random.default_rng(seed)
        names = {"fence_buck": BUCK, "fence_wire": WIRE}[kind]
        rows = np.array(tables[kind], float)
        yaw = np.radians(rows[:, 3])
        ends = rows[:, [0, 2]] + np.stack([np.cos(yaw), np.sin(yaw)], 1) * (rows[:, 4] * 3.0)[:, None]
        cut = np.flatnonzero(np.linalg.norm(rows[1:, [0, 2]] - ends[:-1], axis=1) > 0.3) + 1
        runs = [Run(rows[a:b]) for a, b in zip(np.r_[0, cut], np.r_[cut, len(rows)])]
        for run in runs:
            whole, hand, last = run.far[-1], [], []
            s = 0.0
            while True:
                if not hand:
                    q = run.at(np.array([s + 12.0]))[0]
                    themes = SOUND[kind]
                    hand = deck(rng, themes[min(int(float(noise(q[0], q[1], 150.0, 5)) * 1.35 * len(themes)) if len(themes) > 1 else 0, len(themes) - 1)], last)
                name = hand.pop(0)
                if run.bays and abs(whole - s) <= abs(whole - s - LONG[name]):
                    break
                run.bays.append(name)
                last.append(name)
                s += LONG[name]
        # What catches the eye, dealt over the whole country at once: in a chance order over all bays, each kind out of sight of its like.
        spots = [(r, i) for r, run in enumerate(runs) for i in range(3, len(run.bays) - 4)]
        metres = sum(run.far[-1] for run in runs)
        taken, count = {}, {}
        special = np.zeros((0, 2))
        gone = set()                                                                       # the runs that have a broken place already: one is enough for a fence
        for (every, kinds), wild, apart in ((DOWN[kind], 0.75, 60.0), (ODD[kind], 0.62, 15.0)) + (((SLACK[kind], 0.50, 9.0),) if kind in SLACK else ()):
            left = int(round(metres / every))
            for k in rng.permutation(len(spots)):
                if not left:
                    break
                r, i = spots[k]
                run = runs[r]
                q = run.at(np.array([sum(LONG[b] for b in run.bays[:i]) * run.far[-1] / sum(LONG[b] for b in run.bays)]))[0]
                if kept(*q) > wild or (len(special) and np.linalg.norm(special - q, axis=1).min() < apart) or (kinds is DOWN[kind][1] and r in gone):
                    continue
                sight = {n: np.linalg.norm(np.array(taken.get(n, [(1e9, 1e9)])) - q, axis=1).min() for n in range(len(kinds))}
                able = [n for n in sight if sight[n] > (SIGHT if apart > 10.0 else 45.0)]
                if not able:
                    continue
                n = able[int(np.argmin([count.get((every, m), 0) + 0.9 * rng.random() for m in able]))]
                run.bays[i:i + len(kinds[n])] = kinds[n]
                if kinds is DOWN[kind][1]:
                    gone.add(r)
                taken.setdefault(n, []).append(q)
                count[every, n] = count.get((every, n), 0) + 1
                special = np.vstack([special, q])
                left -= 1
            taken = {}
        out = []
        across, low = OFF[kind]
        for run in runs:
            s = run.starts()
            foot = run.at(s)
            way = np.gradient(foot, axis=0) if len(foot) > 2 else np.repeat(foot[1:] - foot[:1], 2, 0)
            way /= np.linalg.norm(way, axis=1)[:, None]
            more = np.where(rng.random(len(s)) < 0.33, 1.7, 0.8)
            off, down = across * more * np.clip(rng.normal(0, 1, len(s)), -2, 2), low * more * np.abs(rng.normal(0, 1, len(s)))
            off[[0, -1]] = down[[0, -1]] = 0.0                     # the posts that end a run, and the gates' own, stand where they stood
            foot = foot + np.stack([-way[:, 1], way[:, 0]], 1) * off[:, None]
            h = np.array([height(*q) for q in foot]) - down
            state = kept(foot[:, 0], foot[:, 1])
            lean = np.interp(s, 0.5 * (run.far[1:] + run.far[:-1]), run.leans) * (1.35 - 1.15 * smooth(0.42, 0.72, state))
            for i, name in enumerate(run.bays):
                d = foot[i + 1] - foot[i]
                long = float(np.linalg.norm(d))
                slope = (h[i + 1] - h[i]) / long
                nx, nz = -slope * d[0] / long - lean[i] * d[1] / long, -slope * d[1] / long + lean[i] * d[0] / long
                out.append((foot[i, 0], h[i], foot[i, 1], math.degrees(math.atan2(d[1], d[0])), long / LONG[name], nx, nz, 0.5, (names.index(name) + 0.5) / len(names)))
        for fence, a, b, bays in MORE:
            if fence == kind:
                a, d = np.array(a), np.array(b) - np.array(a)
                s = np.r_[0.0, np.cumsum([LONG[n] for n in bays])]
                foot = a + d * (s / s[-1])[:, None]
                for i, name in enumerate(bays):
                    e, h0, h1 = foot[i + 1] - foot[i], height(*foot[i]), height(*foot[i + 1])
                    long = float(np.linalg.norm(e))
                    out.append((foot[i, 0], h0, foot[i, 1], math.degrees(math.atan2(e[1], e[0])), long / LONG[name], -(h1 - h0) / long * e[0] / long, -(h1 - h0) / long * e[1] / long, 0.5, (names.index(name) + 0.5) / len(names)))
        made[kind] = out
        tally = {n: sum(run.bays.count(n) for run in runs) for n in names}
        print(f"{kind}: {len(rows)} bays laid as {len(out)} in {len(runs)} runs; " + ", ".join(f"{n[11:]} {c}" for n, c in tally.items()))
    return made


def kept(x, z):
    """How well a stretch is looked after, 0..1: somebody has straightened a third of it, a third is let go."""
    return 0.72 * noise(x, z, 95.0, 11) + 0.28 * noise(x, z, 31.0, 12)
