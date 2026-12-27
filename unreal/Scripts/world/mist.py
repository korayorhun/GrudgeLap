"""Ground mist at sunrise: where the night's cold air still lies, along the creek and at the feet of the groves (0.98).

Usage: python mist.py <Import/World> [Source/GrudgeLapUE/GlpMist.cpp]        prints how much of the road the mist takes from the driver, and writes the table into the game's source
(after the land has been made anew: a bank lies on the ground it finds)

A bank is one of the engine's local fog volumes: a ball of air whose mist is as thick as DENSITY a metre at the ground and thins to a third every DEPTH metres up. It is
nothing the eye could tell from a painted veil unless it lies in the right places, so the places are picked by hand off the plan of the land: the creek's bed, the wet
meadows, the foot of a grove that the low sun stands behind. The check at the end is the owner's rule that the road stays easy to see.
"""
import json
import sys
from pathlib import Path

import numpy as np

# x and z (south) of the middle, radius, all in metres; metres up to a third; how thick at the ground, a metre.
BANKS = [
    # Along the creek, from the north west round to the south east.
    (-836, -285, 130, 2.2, 0.016), (-800, -70, 135, 2.0, 0.015), (-790, 140, 140, 2.4, 0.017), (-735, 350, 135, 2.0, 0.015),
    (-640, 575, 150, 2.6, 0.017), (-430, 665, 150, 2.2, 0.006), (-160, 655, 145, 2.0, 0.015), (60, 650, 135, 2.4, 0.016),
    (300, 630, 150, 2.2, 0.016), (560, 610, 150, 2.0, 0.015),
    # Before the groves the sun rises behind, dead ahead on the home straight.
    (705, -30, 125, 1.3, 0.017), (640, 120, 105, 1.0, 0.003),
    # In the meadows the road goes round.
    (-420, 105, 120, 0.9, 0.006), (430, -150, 105, 0.9, 0.014), (-35, -185, 95, 0.8, 0.013), (-425, -225, 115, 1.1, 0.016),
    # Before the northern groves.
    (60, -610, 125, 1.5, 0.016), (-330, -690, 140, 1.4, 0.015),
    # South of the home straight.
    (180, 190, 110, 0.8, 0.008), (-60, 420, 120, 1.1, 0.006),
]
EDGE = 8.0      # how soon a ball's rim is through (the radial part, which only softens the edge)
START = 25.0    # metres before the eye without any


def volumes(eye, to, banks, ground):
    """The share of the light that comes through all banks from the points `to` (n, 3: x, up, z) to the points `eye`, by the engine's own sums (LocalFogVolumeCommon.ush)."""
    ray = to - eye
    length = np.linalg.norm(ray, axis=1)
    way = ray / length[:, None]
    through = np.ones(len(eye))
    for (x, z, radius, depth, density), floor in zip(banks, ground):
        start = (eye + way * START - np.array([x, floor, z])) / radius
        run = np.maximum(length - START, 0) / radius
        b = (start * way).sum(1)
        c = (start * start).sum(1) - 1
        h = b * b - c
        inside = h > 0
        root = np.sqrt(np.maximum(h, 0))
        near = np.maximum(-b - root, 0)
        far = np.minimum(np.maximum(-b + root, 0), run)
        near = np.minimum(near, far)
        integral = lambda t: -(c * t + b * t * t + t ** 3 / 3)
        round_ = np.where(inside, np.maximum(EDGE * (integral(far) - integral(near)) * 0.75, 0), 0)
        fall = radius / depth
        slope = np.where(np.abs(way[:, 1]) < 1e-4, np.where(way[:, 1] < 0, -1e-4, 1e-4), way[:, 1])
        first = np.maximum(start[:, 1] * fall, -80)
        height = density / (fall * slope) * (np.exp(-first) - np.exp(-(first + slope * run * fall)))
        veil = (1 - np.exp(-round_)) * (1 - np.exp(-np.maximum(height, 0)))
        through *= (1 - veil) ** radius
    return through


def main():
    world = Path(sys.argv[1])
    height = np.memmap(world / "Data" / "grid_inner.f32", np.float32, "r", shape=(4, 2201, 2201))[0, ::-1]      # its rows run north, the plan's and the banks' z south
    plan = np.load(world / "Plan" / "plan.npz")
    creek = plan["creek"]
    z, x = np.mgrid[-1100:1101, -1100:1101]
    ground = []
    for bx, bz, radius, depth, density in BANKS:
        here = ((x - bx) ** 2 + (z - bz) ** 2 < (0.6 * radius) ** 2) & (creek > 12)
        ground.append(float(np.percentile(height[here], 20)))
    table = [f"\t\t{{ {bx}.f, {bz}.f, {floor:.2f}f, {radius}.f, {depth:.1f}f, {density:.3f}f }}," for (bx, bz, radius, depth, density), floor in zip(BANKS, ground)]
    if len(sys.argv) > 2:
        source = Path(sys.argv[2])
        text = source.read_bytes().decode("utf-8")
        end = "\r\n" if "\r\n" in text else "\n"
        lines = text.split(end)
        first = next(i for i, line in enumerate(lines) if "MistBanks[] = {" in line) + 1
        last = next(i for i in range(first, len(lines)) if lines[i].strip() == "};")
        old, lines[first:last] = lines[first:last], table
        source.write_bytes(end.join(lines).encode("utf-8"))
        print(f"{source.name}: {len(table)} banks, {sum(a != b for a, b in zip(old, table)) + abs(len(old) - len(table))} lines changed")
    else:
        print("\n".join(table))
    frames = np.fromfile(world / "Data" / "frames.f32", np.float32).reshape(-1, 17)
    info = json.loads((world / "Data" / "world.json").read_text())
    for path in info["paths"]:
        road = frames[path["first"]:path["first"] + path["count"]]
        place = road[:, 1:4].astype(float) * (1, 1, -1)      # the simulation's z runs north, the banks' south
        distance = road[:, 13]
        for ahead in (60, 120, 200):
            n = int(np.searchsorted(distance, distance[0] + ahead))
            if n >= len(place):
                continue
            eye = place[:-n] + np.array([0, 1.15, 0])
            seen = volumes(eye, place[n:] + np.array([0, 0.02, 0]), BANKS, ground)
            worst = int(seen.argmin())
            print(f"{path['name']:8s} the road {ahead:3d} m ahead: mean {seen.mean():.2f} of its light, worst twentieth {np.percentile(seen, 5):.2f}, least {seen.min():.2f} at {eye[worst].round(0)}")


if __name__ == "__main__":
    main()
