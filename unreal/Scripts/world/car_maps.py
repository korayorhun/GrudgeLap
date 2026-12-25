"""The cars' own small maps: python car_maps.py <out folder> writes peel.png and film.png.

peel.png: the waves of a sprayed clear coat ("orange peel"), slopes along x and y, 20 times too steep so that eight bits hold them (an ordinary normal map's step is
as big as the whole wave), on a tile of 300 mm. Heights by wavelength from wave-scan measurements of car bodies (Konieczny and Meyer, J. Coat. Technol. Res. 2011):
1-3 mm 1.6, 3-10 mm 5.0, 10-30 mm 11.8 micrometres, together a slope of about half a degree.
film.png: where dust lies on a car that was driven today: soft clouds with fine streaks along x (R) and fine specks (G), on a tile of 1.6 m."""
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


if __name__ == "__main__":
    main(sys.argv[1])
