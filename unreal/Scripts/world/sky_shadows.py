"""The shadows the clear day's clouds lay on the land: a tileable picture of three fields of clouds seen from below, how much sun each place lets through.

Usage: python sky_shadows.py <out folder> <Import/World/Data> [preview.png]
shadows.png   1024 x 1024 over 9216 m: 1 the open sky, down to 0.1 under a cloud's middle. Red: fair-weather cumuli, more than a quarter of the land in shadow. Green: a few little
              ones. Blue: long rolls with open sky between them (which of them a day has: dress.py, DAYS).
shadows.json  its side, and for each field the places from which a game begins (starts): how far the picture is pushed, metres.

How large the clouds are is the driver's matter, not the weather's: he looks over the valley from a man's height, where a border between sun and shade is seen as one only within some three hundred
metres on flat ground, and farther off on what stands upright, a wood, a barn, a slope. Clouds of a kilometre lay over the whole lap or beside it, and in three laps no shadow could be pointed at;
of four hundred metres and less he has sun and shade before him most of the time, and crosses a border every quarter of a minute."""
import json
import os
import site
import sys

sys.path.append(site.getusersitepackages())
import numpy as np
from PIL import Image
from scipy import ndimage

N, SIDE = 1024, 9216.0
TEXEL = SIDE / N
SHARE = 0.36                # of the land under clouds of the first field; four fifths of it have less than half of the sun (photographs of the valley under such clouds: a fifth to a third)
TOWARDS = (-0.431, -0.591, 0.682)      # the day's sun, Unreal's axes; the clouds stand 1400 m over the valley (dress.py CLOUD_SHADOWS_HLSL)
WIND = (5.2, 3.0)                      # metres a second (dress.py cloud_shadows)
STARTS = 12


def noise(cells, seed):
    """Smooth tileable noise with so many cells across the picture."""
    rng = np.random.default_rng(seed)
    grid = rng.normal(size=(cells, cells))
    return ndimage.zoom(np.pad(grid, 3, mode="wrap"), N / cells, order=3, mode="nearest", grid_mode=True)[int(3 * N / cells):, int(3 * N / cells):][:N, :N]


def streaks(along, across, seed):
    """The same with cells several times as long as wide, laid at a slant that closes on itself: a step to the side for every width of the picture."""
    grid = np.random.default_rng(seed).normal(size=(across, along))
    y, x = np.mgrid[0:N, 0:N] / N
    return ndimage.map_coordinates(np.pad(grid, 3, mode="wrap"), [(y + x) % 1.0 * across + 2.5, x * along + 2.5], order=3, mode="nearest")


def unit(field):
    return (field - field.mean()) / field.std()


def clouds(height, share, rim, floor, seed):
    """How much sun a field of clouds lets through: what rises over the rest of the height is cloud. A cloud's rim is thin and lets much through, its middle little, here and there a bit more; the sun's own
    width softens the edge by some fifteen metres. Measured from the rim in metres and not by the height's slope, or a flat cloud never gets dark and a steep one is cut out with scissors."""
    inside = height > np.quantile(height, 1.0 - share)
    margin = 128
    deep = ndimage.distance_transform_edt(np.pad(inside, margin, mode="wrap"))[margin:-margin, margin:-margin] * TEXEL
    k = np.clip(deep / rim, 0.0, 1.0)
    thin = floor * (1.0 + 0.6 * np.clip(unit(noise(61, seed)), -0.7, 1.5))
    return ndimage.gaussian_filter(1.0 - (1.0 - thin) * k * (2.0 - k), 16.0 / TEXEL, mode="wrap")


def cumuli():
    """Fair-weather cumuli, some hundred metres long, in loose clusters."""
    place = noise(27, 11) + 0.75 * noise(43, 12) + 0.7 * noise(7, 16)
    ragged = 0.42 * noise(47, 13) + 0.30 * noise(89, 14) + 0.18 * noise(149, 15)
    return clouds(unit(place) + 0.55 * unit(ragged), SHARE, 70.0, 0.10, 17)


def little():
    """Small clouds far apart: a tenth of the land, their shades two or three hundred metres long."""
    place = noise(29, 21) + 0.6 * noise(47, 22) + 0.3 * noise(5, 23)
    ragged = 0.5 * noise(89, 24) + 0.3 * noise(149, 25)
    return clouds(unit(place) + 0.35 * unit(ragged), 0.14, 60.0, 0.12, 26)


def rolls():
    """Long rolls of cloud, a few hundred metres wide and a kilometre or two long, torn, with open sky between them."""
    place = streaks(7, 23, 41) + 0.6 * streaks(11, 37, 42) + 0.45 * noise(5, 43)
    ragged = 0.42 * noise(47, 44) + 0.34 * noise(89, 45) + 0.2 * noise(149, 46)
    return clouds(unit(place) + 0.6 * unit(ragged), 0.33, 80.0, 0.13, 47)


def laps(data):
    """The two routes as a car drives them, a place and a heading every three seconds of the first minute and a half, Unreal's axes, metres."""
    world = json.load(open(os.path.join(data, "world.json")))
    columns = world["frames"]["columns"]
    frames = np.fromfile(os.path.join(data, "frames.f32"), np.float32).reshape(-1, len(columns))
    paths = {p["name"]: frames[p["first"]:p["first"] + p["count"]] for p in world["paths"]}
    out = []
    for route in ("Stunt", "Speed"):
        line = np.concatenate([paths["Common"], paths[route], paths["Final"]])
        x, y = line[:, columns.index("x")], -line[:, columns.index("z")]
        seconds = np.arange(0.0, 90.0, 3.0)
        run = np.minimum(27.0 * np.maximum(seconds - 2.0, 0.0), len(x) - 12.0).astype(int)      # a frame lies a metre behind the other
        way = np.stack([x[run + 10] - x[run], y[run + 10] - y[run]], 1)
        out.append((seconds, np.stack([x[run], y[run]], 1), way / np.maximum(np.linalg.norm(way, axis=1), 1e-6)[:, None]))
    return out


def sunlight(field, place, seconds, start):
    """The field over the places (... x 2) so many seconds after a game's start."""
    over = 1400.0 / TOWARDS[2]
    at = [(place[..., k] + TOWARDS[k] * over - WIND[k] * seconds + start[k]) / TEXEL - 0.5 for k in (1, 0)]
    return ndimage.map_coordinates(field, [a % N for a in at], order=1, mode="grid-wrap")


def starts_of(field, routes, seed):
    """Where the pattern lies when a game begins: the car in the sun for its first seconds with shade in view, sun and shade before the driver for as much of a lap as can be had, and himself in the shade for a
    quarter of it at most. The best of some hundreds, none beside another."""
    rng = np.random.default_rng(seed)
    away = np.geomspace(30.0, 350.0, 8)
    turn = np.radians(np.linspace(-32.0, 32.0, 11))
    ahead, aside = (np.outer(away, f(turn)).ravel() for f in (np.cos, np.sin))
    marks = []
    for start in rng.uniform(0.0, SIDE, (700, 2)):
        worth = []
        for seconds, place, way in routes:
            car = sunlight(field, place, seconds, start)
            side = np.stack([-way[:, 1], way[:, 0]], 1)
            fan = place[:, None] + way[:, None] * ahead[None, :, None] + side[:, None] * aside[None, :, None]
            shade = (sunlight(field, fan, seconds[:, None], start) < 0.55).mean(1)
            mixed = ((shade > 0.08) & (shade < 0.92)).mean()
            under = (car < 0.55).mean()
            worth.append(mixed - 3.0 * max(under - 0.26, 0.0) - 2.0 * (car[:4] < 0.9).mean() + 0.3 * (0.06 < shade[0] < 0.6))
        marks.append((min(worth), *start))
    chosen = []
    for mark, x, y in sorted(marks, reverse=True):
        if all(np.hypot((x - a + SIDE / 2) % SIDE - SIDE / 2, (y - b + SIDE / 2) % SIDE - SIDE / 2) > 350.0 for a, b in chosen):
            chosen.append((x, y))
        if len(chosen) == STARTS:
            break
    print(f"starts: worth {marks and max(marks)[0]:.2f} to {mark:.2f}, the middle of all {np.median([m[0] for m in marks]):.2f}")
    return [[round(float(v)) for v in one] for one in chosen]


def main():
    out, data = sys.argv[1:3]
    os.makedirs(out, exist_ok=True)
    fields = [np.clip(field(), 0.0, 1.0) for field in (cumuli, little, rolls)]
    for name, field in zip(("cumuli", "little", "rolls"), fields):
        print(f"{name}: under half of the sun {100 * (field < 0.5).mean():.0f} % of the land, mean sun {field.mean():.2f}, darkest {field.min():.2f}")
    routes = laps(data)
    starts = [starts_of(field, routes, 71 + k) for k, field in enumerate(fields)]
    Image.fromarray((np.stack(fields, -1) * 255.0 + 0.5).astype(np.uint8), "RGB").save(os.path.join(out, "shadows.png"))
    json.dump({"side": SIDE, "share": round(float((fields[0] < 0.5).mean()), 4), "mean": round(float(fields[0].mean()), 4), "starts": starts}, open(os.path.join(out, "shadows.json"), "w"), indent=1)
    if len(sys.argv) > 3:
        Image.fromarray((np.concatenate(fields, 1) * 255).astype(np.uint8), "L").save(sys.argv[3])


if __name__ == "__main__":
    main()
