"""The cars' own small maps: python car_maps.py <out folder> writes peel.png, film.png, beads.png and run.png.

peel.png: the waves of a sprayed clear coat ("orange peel"), slopes along x and y, 20 times too steep so that eight bits hold them (an ordinary normal map's step is
as big as the whole wave), on a tile of 300 mm. Heights by wavelength from wave-scan measurements of car bodies (Konieczny and Meyer, J. Coat. Technol. Res. 2011):
1-3 mm 1.6, 3-10 mm 5.0, 10-30 mm 11.8 micrometres, together a slope of about half a degree.
film.png: where dust lies on a car that was driven today: soft clouds with fine streaks along x (R) and fine specks (G), on a tile of 1.6 m.
beads.png: rain standing in beads on a clear coat: their slopes along x and y (R, G: 0.5 is flat, 0 and 1 are slopes of 2) and where one stands (B), on a tile of 200 mm.
run.png: where the water runs off, for the look from three metres and more, at which the beads are finer than a pixel (0.98): tracks a finger wide and a hand to two feet long that go down the picture,
and patches where it stands as a film. How the surface leans there along x and y (R, G: 0.5 is flat, 0 and 1 are 0.5), and how much of the sheet still stands in beads (B), on a tile of 900 mm."""
import os
import sys

import numpy as np
from PIL import Image

SIZE = 1024
PEEL_MM = 300.0
BANDS = ((1.0, 3.0, 1.6), (3.0, 10.0, 5.0), (10.0, 30.0, 11.8))   # wavelengths from, to (mm), height deviation (micrometres)
STEEPER = 20.0


def spectrum(seed):
    return np.fft.rfft2(np.random.default_rng(seed).standard_normal((SIZE, SIZE)))


def peel():
    f = np.hypot(np.fft.fftfreq(SIZE)[:, None], np.fft.rfftfreq(SIZE)[None, :]) * SIZE / PEEL_MM   # cycles per mm
    height = np.zeros((SIZE, SIZE))
    for i, (short, long, deviation) in enumerate(BANDS):
        with np.errstate(divide="ignore"):
            wave = np.where(f > 0, 1.0 / f, np.inf)
        band = np.exp(-0.5 * (np.log(wave / np.sqrt(short * long)) / (0.5 * np.log(long / short))) ** 2)
        part = np.fft.irfft2(spectrum(11 + i) * band, s=(SIZE, SIZE))
        height += part / part.std() * deviation * 1e-3   # mm
    step = PEEL_MM / SIZE
    slopes = [(np.roll(height, -1, axis) - np.roll(height, 1, axis)) / (2.0 * step) for axis in (1, 0)]
    return slopes


def film():
    fy, fx = np.fft.fftfreq(SIZE)[:, None] * SIZE, np.fft.rfftfreq(SIZE)[None, :] * SIZE   # cycles per tile
    def layer(seed, low, high, stretch=1.0):
        f = np.hypot(fy, fx * stretch)
        band = np.where((f > low) & (f < high), 1.0 / np.maximum(f, 1.0), 0.0)
        part = np.fft.irfft2(spectrum(seed) * band, s=(SIZE, SIZE))
        return part / part.std()
    clouds = 0.62 * layer(31, 0.5, 40) + 0.45 * layer(32, 6, 260, 7.0) + 0.25 * layer(33, 40, 400)
    specks = np.maximum(layer(34, 60, 500) - 1.9, 0.0)
    return 1.0 / (1.0 + np.exp(-1.7 * clouds)), np.clip(specks / 1.6, 0.0, 1.0)


def beads():
    """Many small drops and few large ones, none on another: caps of a sphere that meet the paint at 55 to 70 degrees, as on a coat that was waxed once. Large ones are drawn out of round."""
    rng, step = np.random.default_rng(41), 200.0 / SIZE
    slopes, stands = np.zeros((2, SIZE, SIZE)), np.zeros((SIZE, SIZE))
    radii = np.sort(np.clip(0.55 * (1.0 - rng.random(5200)) ** (-1.0 / 2.1), 0.55, 4.2))[::-1]          # mm
    for r in radii:
        for _ in range(12):
            x, y = rng.random(2) * SIZE
            reach = int(r / step * 1.35) + 2
            i, j = np.arange(int(y) - reach, int(y) + reach + 1), np.arange(int(x) - reach, int(x) + reach + 1)
            place = np.ix_(i % SIZE, j % SIZE)
            dx, dy = (j[None, :] + 0.5 - x) * step, (i[:, None] + 0.5 - y) * step
            turn, long = rng.random() * 2 * np.pi, 1.0 + 0.30 * rng.random() * min(r / 2.0, 1.0)
            u, v = (dx * np.cos(turn) + dy * np.sin(turn)) / long, (dy * np.cos(turn) - dx * np.sin(turn)) * long
            away = np.hypot(u, v) + 0.10 * r * np.sin(3.0 * np.arctan2(v, u) + 9.0 * turn) * min(r / 3.0, 1.0)
            if (stands[place][away < r + 0.25] > 0).any():
                continue
            ball = r / np.sin(np.radians(rng.uniform(55.0, 70.0)))
            cap = away < r
            steep = 1.0 / np.sqrt(np.maximum(ball * ball - away * away, 1e-3))
            for axis, d in ((0, dx), (1, dy)):
                part = slopes[axis][place]
                part[cap] = (np.broadcast_to(-d, cap.shape) * steep)[cap]
                slopes[axis][place] = part
            part = stands[place]
            part[cap] = 1.0
            stands[place] = part
            break
    return slopes, stands


RUN_MM = 900.0


def run():
    """A height in millimetres: patches of standing water with a steep rim, and drops on their way down, each with the track it leaves. A track is swept clean: what beads stood there went with the drop;
    small ones gather again in its upper part."""
    step, rng = RUN_MM / SIZE, np.random.default_rng(71)
    fy, fx = np.fft.fftfreq(SIZE)[:, None] * SIZE, np.fft.rfftfreq(SIZE)[None, :] * SIZE   # cycles per tile
    def layer(seed, short, long, stretch):
        """Smooth noise of the wavelengths between two lengths (mm), drawn out down the picture."""
        f = np.hypot(fy * stretch, fx)
        part = np.fft.irfft2(spectrum(seed) * np.where((f > RUN_MM / long) & (f < RUN_MM / short), 1.0 / np.maximum(f, 1.0), 0.0), s=(SIZE, SIZE))
        return part / part.std()
    def soft(field, mm):
        return np.fft.irfft2(np.fft.rfft2(field) * np.exp(-2.0 * (np.pi * mm / RUN_MM) ** 2 * (fx ** 2 + fy ** 2)), s=(SIZE, SIZE))
    height, swept = np.zeros((SIZE, SIZE)), np.zeros((SIZE, SIZE))
    # Standing water: its rim is as steep as a drop's, its middle nearly level.
    stands = 1.0 / (1.0 + np.exp(-14.0 * (layer(72, 22, 170, 1.6) - 1.05)))
    height += 1.1 * soft(stands, 2.2)
    swept = np.maximum(swept, stands)
    for _ in range(58):
        long, wide = rng.uniform(180.0, 640.0), rng.uniform(5.0, 11.0)                       # the track's length and half its width
        n = int(long / step)
        # Down, with a drift now and then: a drop goes round what holds it.
        aside = np.cumsum(np.convolve(rng.normal(0.0, 1.0, n + 36), np.ones(37) / 37.0, "valid")[:n]) * 1.15 * step
        x0, y0 = rng.random(2) * SIZE
        along = np.arange(n) / n
        breadth = wide * (0.55 + 0.45 * along) * (1.0 + 0.22 * np.interp(along, np.linspace(0, 1, 14), rng.normal(0.0, 1.0, 14)))
        reach = int(2.2 * wide / step) + 3
        off = np.arange(-reach, reach + 1)
        rows = (int(y0) + np.arange(n)) % SIZE
        middle = x0 + aside / step
        cols = (np.floor(middle)[:, None] + off[None, :]).astype(int)
        away = np.abs((cols + 0.5 - middle[:, None]) * step) / np.maximum(breadth, 2.0)[:, None]
        thick = 0.16 + 0.10 * along + 0.95 * np.exp(-((1.0 - along) * long / 16.0) ** 2)        # a thin film, and the drop itself at its lower end
        profile = np.clip(1.0 - away ** 2, 0.0, 1.0) * np.minimum(1.0, (n - np.arange(n)) * step / 6.0)[:, None]
        at = (rows[:, None], cols % SIZE)
        height[at] = np.maximum(height[at], profile * thick[:, None])
        swept[at] = np.maximum(swept[at], np.clip(2.6 * (1.0 - away), 0.0, 1.0) * (np.minimum(1.0, 0.25 + 1.0 * along) * np.clip(0.85 + 0.25 * np.interp(along, np.linspace(0, 1, 9), rng.normal(0.0, 1.0, 9)), 0.2, 1.0))[:, None])
    height = soft(height, 1.6) + 0.05 * layer(74, 14, 60, 1.0)
    slopes = [-(np.roll(height, -1, axis) - np.roll(height, 1, axis)) / (2.0 * step) for axis in (1, 0)]      # the way the surface leans: down its height
    beaded = (1.0 - np.clip(soft(swept, 1.5), 0.0, 1.0)) * np.clip(0.80 + 0.20 * layer(75, 16, 90, 1.0), 0.25, 1.0)
    return slopes, beaded


def main(folder):
    os.makedirs(folder, exist_ok=True)
    x, y = peel()
    print(f"peel: slope deviation {np.hypot(x, y).std():.4f}, x {x.std():.4f}, y {y.std():.4f}, most {max(np.abs(x).max(), np.abs(y).max()):.3f} (the map holds {1 / STEEPER:.3f})")
    stored = [np.clip(s * STEEPER, -1.0, 1.0) for s in (x, y)]
    z = np.sqrt(np.clip(1.0 - stored[0] ** 2 - stored[1] ** 2, 0.0, 1.0))
    Image.fromarray(np.uint8(np.round((np.dstack([stored[0], stored[1], z]) * 0.5 + 0.5) * 255.0))).save(os.path.join(folder, "peel.png"))
    clouds, specks = film()
    Image.fromarray(np.uint8(np.round(np.dstack([clouds, specks, np.zeros_like(clouds)]) * 255.0))).save(os.path.join(folder, "film.png"))
    print(f"film: clouds mean {clouds.mean():.2f}, specks on {100.0 * (specks > 0.05).mean():.1f} % of it")
    slopes, stands = beads()
    Image.fromarray(np.uint8(np.round(np.dstack([np.clip(slopes[0] / 4.0 + 0.5, 0, 1), np.clip(slopes[1] / 4.0 + 0.5, 0, 1), stands]) * 255.0))).save(os.path.join(folder, "beads.png"))
    print(f"beads: on {100.0 * stands.mean():.0f} % of it, slope deviation {np.hypot(*slopes)[stands > 0].std():.2f}")
    slopes, beaded = run()
    Image.fromarray(np.uint8(np.round(np.dstack([np.clip(slopes[0] + 0.5, 0, 1), np.clip(slopes[1] + 0.5, 0, 1), beaded]) * 255.0))).save(os.path.join(folder, "run.png"))
    print(f"run: beads on {100.0 * beaded.mean():.0f} % of it, slope deviation {np.hypot(*slopes).std():.3f}, over 0.1 on {100.0 * (np.hypot(*slopes) > 0.1).mean():.0f} %")


if __name__ == "__main__":
    main(sys.argv[1])
