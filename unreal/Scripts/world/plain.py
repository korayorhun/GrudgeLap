"""The open plain between the circuit and the mountains, beyond the plan's edge (0.98): what stands on it. Read by plan.py.

Until 0.97 a ring of invented hills under a closed wood shut the circuit in on every side. Towards the mountains it is open now (physics/Track/TerrainField.cs, Openness), and the plain runs to
their foot as it does in the valley, where one looks from Mormon Row over three kilometres of sagebrush. A plain without anything on it has no depth: seen from a car's seat all of it beyond
the first kilometre is two pixels high. What tells the distance are the things that stand on it, each smaller and bluer than the one before: the creek, which goes on from the plan's edge to the
river, the cottonwoods some settler set along his ditch, groves in the hollows, and the thin dark line of spruce along the river under the mountains. They stand apart: on photographs
from there a third to two thirds of the range's foot has nothing before it.

Everything draws from generators of its own. x east, z north, metres, as in plan.py.
"""
import numpy as np
from scipy import ndimage

# The creek beyond the plan: it leaves it where plan.CREEK ends.
CREEK = [(1100, -520), (1235, -548), (1370, -640), (1500, -650), (1690, -760), (1820, -930), (2010, -1010), (2190, -1150), (2330, -1290), (2480, -1490), (2700, -1640), (2880, -1800), (3072, -1880)]
# Old cottonwoods along the settlers' ditches, as photographs from Mormon Row have them: clumps whose crowns have grown into one another, and wide gaps between. The ditch; how long a clump and how
# long the gap after it is, least and most, metres.
DITCHES = [
    ([(1165, 640), (1195, 330), (1150, 20), (1215, -300), (1185, -760), (1010, -1140), (640, -1180), (330, -1250)], (14.0, 75.0), (50.0, 230.0)),
    ([(1640, 960), (1700, 520), (1610, 60), (1720, -420), (1560, -900), (1350, -1420), (960, -1760), (560, -1820)], (12.0, 60.0), (100.0, 400.0)),
]
# Groves, as plan.GROVES: x, z, radius along, radius across, direction in degrees, kind, trees per 100 m2.
GROVES = [
    (1926, 305, 74, 15, 82, "conifer", 0.9), (2348, 82, 90, 16, 95, "mixed", 0.8), (1782, -250, 48, 14, 70, "aspen", 1.5), (2318, -621, 84, 14, 100, "conifer", 0.9), (1276, -455, 26, 11, 40, "aspen", 1.7),
    (1590, -1430, 62, 15, 130, "mixed", 0.9), (930, -1330, 38, 13, 150, "aspen", 1.6), (1225, -1887, 92, 16, 160, "conifer", 0.9), (790, -2180, 76, 14, 170, "conifer", 0.9), (1890, 1010, 60, 16, 60, "conifer", 0.9),
    (1480, 60, 12, 8, 0, "conifer", 1.4),
]
# The river's own trees under the range: the line they follow, the length of a group and of the gap after it, least and most.
RIVER = [(2560, 1420), (2700, 1120), (2790, 760), (2660, 380), (2780, -40), (2700, -520), (2840, -980), (2690, -1420), (2590, -1960), (2280, -2380), (1780, -2620), (1220, -2780), (640, -2720)]
RIVER_GROUP, RIVER_GAP = (45.0, 260.0), (60.0, 340.0)
LONE = 34            # trees that stand alone, all over the opening
SPACING = {"cottonwood": 6.0, "aspen": 3.2, "conifer": 4.2}


def along(points, step):
    """Points every `step` metres along a line, and its direction there."""
    p = np.array(points, float)
    length = np.r_[0.0, np.cumsum(np.hypot(*np.diff(p, axis=0).T))]
    s = np.arange(0.0, length[-1], step)
    at = np.stack([np.interp(s, length, p[:, k]) for k in (0, 1)], 1)
    way = np.stack([np.interp(s + 0.5, length, p[:, k]) - np.interp(s - 0.5, length, p[:, k]) for k in (0, 1)], 1)
    return s, at, way / np.maximum(np.hypot(*way.T), 1e-6)[:, None]


def course(step=2.0):
    """The creek's middle line, meandering."""
    rng = np.random.default_rng(9811)
    s, at, way = along(CREEK, step)
    bend = ndimage.gaussian_filter1d(rng.normal(0, 1, len(s)), 26.0 / step)
    fine = ndimage.gaussian_filter1d(rng.normal(0, 1, len(s)), 9.0 / step)
    off = (13.0 * bend / bend.std() + 4.0 * fine / fine.std()) * np.clip(s / 60.0, 0, 1) * np.clip((s[-1] - s) / 60.0, 0, 1)
    return at + off[:, None] * np.stack([-way[:, 1], way[:, 0]], 1)


def trees(opened, half, step):
    """Every tree of the open plain as (x, z, species, size 0..1). opened: how far the ring of hills is open, rows running south from -half, every `step` metres; nothing stands where the hills
    begin, nor on the plan, whose trees are its own."""
    rng = np.random.default_rng(9812)
    placed, cells = [], {}

    def stand(x, z, species, size):
        gap = SPACING[species]
        i, j = int(x // 8), int(z // 8)
        if any((x - q[0]) ** 2 + (z - q[1]) ** 2 < gap * gap for di in (-1, 0, 1) for dj in (-1, 0, 1) for q in cells.get((i + di, j + dj), ())):
            return
        cells.setdefault((i, j), []).append((x, z))
        placed.append((x, z, species, float(np.clip(size, 0.05, 1.0))))

    for line, clump, gap in DITCHES:
        s, at, way = along(line, 1.0)
        where = rng.uniform(0.0, gap[1])
        while where < s[-1]:
            end = min(where + rng.uniform(*clump), s[-1])
            tall = rng.normal(0.62, 0.10)
            for _ in range(int((end - where) / 3.2) + 2):
                k = min(int(rng.uniform(where, end)), len(s) - 1)
                stand(*(at[k] + np.array([-way[k][1], way[k][0]]) * rng.normal(0, 3.2)), "cottonwood", rng.normal(tall, 0.13))
            where = end + rng.uniform(*gap)
    for x, z, far, across, direction, kind, density in GROVES:
        a = np.radians(direction)
        for _ in range(int(np.pi * far * across * density / 100.0 * 1.6)):
            r, t = np.sqrt(rng.random()), rng.uniform(0, 2 * np.pi)
            u, v = r * np.cos(t), r * np.sin(t)
            # Lower towards the rim, as a grove that spreads by its roots is.
            species = kind if kind != "mixed" else ("conifer" if rng.random() < 0.6 else "aspen")
            stand(x + far * u * np.cos(a) - across * v * np.sin(a), z + far * u * np.sin(a) + across * v * np.cos(a), species, rng.normal(0.74, 0.14) - 0.45 * r ** 3)
    # By the creek: cottonwoods in loose company, long bare stretches between.
    line = course(6.0)
    company = ndimage.gaussian_filter1d(np.random.default_rng(9813).normal(0, 1, len(line)), 9.0)
    company = company / company.std()
    for p, c in zip(line[4:], company[4:]):
        if rng.random() < 0.34 * np.clip(0.35 + 0.9 * c, 0.0, 1.0):
            stand(*(p + rng.normal(0, 7.0, 2)), "cottonwood" if rng.random() < 0.8 else "conifer", rng.normal(0.62, 0.20))
    # Along the river under the mountains.
    s, at, way = along(RIVER, 1.0)
    where = 0.0
    while where < s[-1]:
        end = min(where + rng.uniform(*RIVER_GROUP), s[-1])
        for _ in range(int((end - where) * 0.17)):
            k = min(int(rng.uniform(where, end)), len(s) - 1)
            edge = min(k - where, end - k) / 30.0
            stand(*(at[k] + np.array([-way[k][1], way[k][0]]) * rng.normal(0, 11.0)), "conifer" if rng.random() < 0.72 else "cottonwood", rng.normal(0.70, 0.17) - 0.25 * max(1.0 - edge, 0.0))
        where = end + rng.uniform(*RIVER_GAP)
    for _ in range(LONE):
        x, z = rng.uniform(1120, 2700), rng.uniform(-2500, 1200)
        stand(x, z, "conifer" if rng.random() < 0.7 else "cottonwood", rng.normal(0.55, 0.2))
    x, z = np.array([t[:2] for t in placed]).T
    square = np.maximum(np.abs(x), np.abs(z))
    keep = (ndimage.map_coordinates(opened, [(half - z) / step, (x + half) / step], order=1, mode="nearest") > 0.80) & (square > 1104.0) & (square < half - 30.0)
    return [t for t, k in zip(placed, keep) if k]


def outliers(wood, opened, aspen, half, step):
    """Single trees before the rim of the woods that end in the opening, the closer together the nearer they stand to it, as (x, z, species, size 0..1). wood, opened, aspen: rows running south
    from -half, every `step` metres."""
    rng = np.random.default_rng(9815)
    away = ndimage.distance_transform_edt(wood < 0.30) * step
    c = np.arange(wood.shape[0]) * step - half
    square = np.maximum(np.abs(c)[None], np.abs(c)[:, None])
    row, column = np.nonzero((opened > 0.05) & (away > 0.0) & (away < 260.0) & (square > 1104.0) & (square < half - 30.0))
    picked = rng.random(len(row)) < 0.034 * np.exp(-away[row, column] / 60.0)
    row, column = row[picked], column[picked]
    x, z = c[column] + rng.uniform(-3.0, 3.0, len(row)), -c[row] + rng.uniform(-3.0, 3.0, len(row))
    size = np.clip(rng.normal(0.5, 0.2, len(row)), 0.05, 1.0)
    return [(float(a), float(b), "aspen" if leafy else "conifer", float(s)) for a, b, leafy, s in zip(x, z, aspen[row, column] > 0.5, size)]
