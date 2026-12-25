"""The cars' own small maps: python car_maps.py <out folder> writes peel.png, film.png and beads.png.

peel.png: the waves of a sprayed clear coat ("orange peel"), slopes along x and y, 20 times too steep so that eight bits hold them (an ordinary normal map's step is
as big as the whole wave), on a tile of 300 mm. Heights by wavelength from wave-scan measurements of car bodies (Konieczny and Meyer, J. Coat. Technol. Res. 2011):
1-3 mm 1.6, 3-10 mm 5.0, 10-30 mm 11.8 micrometres, together a slope of about half a degree.
film.png: where dust lies on a car that was driven today: soft clouds with fine streaks along x (R) and fine specks (G), on a tile of 1.6 m.
beads.png: rain standing in beads on a clear coat: their slopes along x and y (R, G: 0.5 is flat, 0 and 1 are slopes of 2) and where one stands (B), on a tile of 200 mm."""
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


if __name__ == "__main__":
    main(sys.argv[1])
