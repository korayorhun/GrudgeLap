"""One whole photographed sky for an hour or a weather: Import/World/Sky/<name>.png (rgb: its light) and <name>.json (where its sun or moon stands).

Usage: python sky_photo.py <the .hdr of a "pure sky", upper half used> <name> <out folder> [contrast]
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


def main():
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


if __name__ == "__main__":
    main()
