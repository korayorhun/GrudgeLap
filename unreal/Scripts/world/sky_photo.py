"""One whole photographed sky for an hour or a weather: Import/World/Sky/<name>.png (rgb: its light) and <name>.json (where its sun or moon stands).

Usage: python sky_photo.py <the .hdr of a "pure sky", upper half used> <name> <out folder> [contrast]
       python sky_photo.py round <name> <out folder> [clear]        "round" again, of a finished picture; clear: a sky with its sun or moon in it
       python sky_photo.py range <name> <out folder> <degrees>      "horizon" again, of a finished picture: the haze before the range takes the colour of the sky behind it
       python sky_photo.py starless <name> <out folder>             paints out the stars a night's photograph has in the gaps of its clouds, for a deck that is to be closed
degrees: round from the picture's sun or moon to where the range stands. The horizon's whole ring holds the glow about a low sun, which laid cream before mountains that
stand on the far side of the sky; under a closed deck the ring is even and stays.
contrast: an exponent on the light over its mean (1: as photographed); a closed deck, seen in a picture made for the land under it, is nearly white, and 1.4 brings its
folds back, as a photographer's grey graduated filter does.

The clear day takes only the clouds of its photograph and keeps the engine's blue (sky_clouds.py). A low sun, a closed deck and a moonlit night have no
clear blue of their own to keep: their photographs are shown as they are, and the engine's air stays only before the land.

Coding: p is the light over the sky's mean (its horizontal illuminance over pi, the sun's own disc left out), q = p / (p + 1), sRGB, 8 bits with a grain of one step
so that the wide gradients do not show bands; dress.py (sky) multiplies p by the hour's light in cd/m2."""
import json
import os
import site
import sys

sys.path.append(site.getusersitepackages())
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from PIL import Image
from scipy import ndimage

import hdr


ROUND_UP = (1.5, 4.0, 7.0, 11.0, 16.0)   # degrees


def of_the_round(name, out, clear=False, steps=48):
    """The light of the finished picture round the horizon, for some heights (ROUND_UP) and all the way round from the picture's left side on: what the air before the land gives back in each
    direction, so that a hill ends in the colour of the very cloud behind it. A little softened; where a dark cloud stands beside a pale one the dark one's, for a hill paler than its sky
    looks cut out of paper and a darker one never does. A clear sky's air has one colour for all heights, 3 to 9 degrees up: taken by height the red of its lowest degrees beside the sun lay
    as brown smoke at the range's foot."""
    heights, half, near, soft = ((6.0,), 3.0, 1, 18.0) if clear else (ROUND_UP, 1.2, 13, 6.0)   # degrees, degrees either way; how far a darker cloud reaches and how soft, half degrees
    path = os.path.join(out, f"{name}.json")
    about = json.load(open(path))
    q = np.asarray(Image.open(os.path.join(out, about["picture"])).convert("RGB"), np.float32) / 255.0
    h, w, _ = q.shape
    up = 90.0 - (np.arange(h) + 0.5) / h * 90.0
    q, up = q[up < max(ROUND_UP) + 2.0], up[up < max(ROUND_UP) + 2.0]
    q = np.where(q <= 0.04045, q / 12.92, ((q + 0.055) / 1.055) ** 2.4)
    p = q / np.maximum(1.0 - q, 1e-3)
    rows = []
    for height in heights:
        band = p[np.abs(up - height) < half]
        row = np.stack([np.median(part.reshape(-1, 3), 0) for part in np.array_split(band, 720, axis=1)])
        light = row @ np.array([0.2126, 0.7152, 0.0722])
        least = ndimage.minimum_filter1d(light, near, mode="wrap")
        row = ndimage.gaussian_filter1d(row * (least / light)[:, None], soft, axis=0, mode="wrap")
        at = (np.arange(steps) + 0.5) / steps * 720 - 0.5
        left = np.floor(at).astype(int)
        rows.append([[round(float(v), 3) for v in one] for one in row[left] + (row[(left + 1) % 720] - row[left]) * (at - left)[:, None]])
        print(name, f"round, {height:g} degrees up:", " ".join(f"{one[1]:.2f}" for one in rows[-1][::2]))
    about["round"] = {"up": list(heights), "light": rows}
    json.dump(about, open(path, "w"), indent=1)


def of_the_range(name, out, degrees):
    """The middle light of the finished picture 5 to 10 degrees up, within 40 degrees of where the range stands, in the picture's own unit."""
    path = os.path.join(out, f"{name}.json")
    about = json.load(open(path))
    q = np.asarray(Image.open(os.path.join(out, about["picture"])).convert("RGB"), np.float32) / 255.0
    h, w, _ = q.shape
    up = 90.0 - (np.arange(h) + 0.5) / h * 90.0
    away = np.abs((((np.arange(w) + 0.5) / w - about["sun_u"]) * 360.0 - degrees + 180.0) % 360.0 - 180.0)
    q = q[(up > 5.0) & (up < 10.0)][:, away < 40.0].reshape(-1, 3)
    q = np.where(q <= 0.04045, q / 12.92, ((q + 0.055) / 1.055) ** 2.4)
    p = np.median(q / np.maximum(1.0 - q, 1e-3), 0)
    print(name, "horizon", about["horizon"], "->", p.round(4).tolist())
    about["horizon"], about["range"] = p.round(4).tolist(), degrees
    json.dump(about, open(path, "w"), indent=1)


def starless(name, out):
    """Points of light a few pixels wide that stand out from what is round them take its tone."""
    path = os.path.join(out, f"{name}.png")
    picture = np.asarray(Image.open(path).convert("RGB"))
    # What stands out from the darkest of its neighbourhood opened again, and is small: the clouds' own edges stand out too, but they are long.
    light = picture.max(-1)
    over = light.astype(np.int16) - ndimage.maximum_filter(ndimage.minimum_filter(light, 11), 11)
    star = ndimage.binary_propagation(over > 18, mask=over > 9)
    marks, count = ndimage.label(star)
    size = np.bincount(marks.ravel())
    star &= size[marks] < 90
    wide = ndimage.binary_dilation(star, iterations=2)
    # The tone round about, the stars themselves left out.
    rest = (~wide).astype(np.float32)
    weight = ndimage.gaussian_filter(rest, 4.0)
    share = np.clip(ndimage.gaussian_filter(wide.astype(np.float32), 0.8), 0.0, 1.0)
    grain = np.random.default_rng(5)
    result = picture.copy()
    for c in range(3):
        tone = ndimage.gaussian_filter(picture[..., c] * rest, 4.0) / np.maximum(weight, 1e-3) + grain.random(light.shape, np.float32) * 2.0 - 1.0
        result[..., c] = np.clip(picture[..., c] * (1.0 - share) + tone * share + 0.5, 0, 255).astype(np.uint8)
    Image.fromarray(result).save(path, compress_level=3)
    print(name, f"{int((size[1:] < 90).sum())} points of light painted out")


def main():
    if sys.argv[1] == "starless":
        starless(sys.argv[2], sys.argv[3])
        return
    if sys.argv[1] == "range":
        of_the_range(sys.argv[2], sys.argv[3], float(sys.argv[4]))
        return
    if sys.argv[1] == "round":
        of_the_round(sys.argv[2], sys.argv[3], "clear" in sys.argv[4:])
        return
    source, name, out = sys.argv[1:4]
    contrast = float(sys.argv[4]) if len(sys.argv) > 4 else 1.0
    width = 8192
    os.makedirs(out, exist_ok=True)
    photo = hdr.read(source)
    photo = photo[:photo.shape[0] // 2]
    k = photo.shape[1] // width
    if k > 1:
        photo = photo[:photo.shape[0] // k * k].reshape(photo.shape[0] // k, k, width, k, 3).mean((1, 3))
    h, w, _ = photo.shape
    up = (0.5 - (np.arange(h) + 0.5) / (2 * h)) * np.pi
    light = photo @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    if contrast != 1.0:
        share = np.cos(up)[:, None] / np.cos(up).sum() / w
        photo = photo * (np.maximum(light, 1e-6) / float((light * share).sum()))[..., None] ** (contrast - 1.0)
        light = photo @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    step = w // 1024
    small = light[:h // step * step].reshape(h // step, step, w // step, step).mean((1, 3))
    y, x = np.unravel_index(np.argmax(ndimage.gaussian_filter(small, 1.0, mode=("nearest", "wrap"))), small.shape)
    sun = (0.5 - (y + 0.5) / (2 * small.shape[0])) * np.pi, (x + 0.5) / small.shape[1] * 2 * np.pi
    # The light the sky lays on level ground, without what lies within three degrees of the sun: that is the sun's own.
    around = (np.arange(w) + 0.5) / w * 2 * np.pi
    cos = np.sin(up)[:, None] * np.sin(sun[0]) + np.cos(up)[:, None] * np.cos(sun[0]) * np.cos(around[None] - sun[1])
    share = (np.sin(up) * np.cos(up) * (np.pi / (2 * h)) * (2 * np.pi / w))[:, None] * (cos < np.cos(np.radians(3.0)))
    mean = float((light * share).sum() / np.pi)
    colour = np.array([(photo[..., c] * share).sum() for c in range(3)])
    colour = colour / (colour @ np.array([0.2126, 0.7152, 0.0722]))
    horizon = photo[(up > np.radians(1.0)) & (up < np.radians(4.0))].mean((0, 1)) / mean
    p = np.maximum(photo / mean, 0.0)
    q = p / (p + 1.0)
    q = np.where(q <= 0.0031308, q * 12.92, 1.055 * np.maximum(q, 1e-9) ** (1 / 2.4) - 0.055)
    rng = np.random.default_rng(3)
    picture = np.clip(q * 255.0 + rng.random(q.shape, np.float32), 0, 255).astype(np.uint8)
    Image.fromarray(picture).save(os.path.join(out, f"{name}.png"), compress_level=3)
    about = {"picture": f"{name}.png", "source": os.path.basename(source), "sun_u": round(float(sun[1] / (2 * np.pi)), 5), "sun_up": round(float(np.degrees(sun[0])), 2),
             "colour": colour.round(4).tolist(), "horizon": horizon.round(4).tolist(), "clipped": round(float((q.max(-1) >= 0.992).mean()), 6)}
    json.dump(about, open(os.path.join(out, f"{name}.json"), "w"), indent=1)
    print(name, about)
    of_the_round(name, out)


if __name__ == "__main__":
    main()
