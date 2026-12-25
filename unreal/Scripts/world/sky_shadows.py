"""The shadows the clear day's clouds lay on the land: a tileable picture of a field of fair-weather clouds seen from below, how much sun each place lets through.

Usage: python sky_shadows.py <out folder> [preview.png]
shadows.png   1024 x 1024 over 9216 m: 1 the open sky, down to 0.12 under a cloud's middle; about a quarter of the land lies in shadow."""
import json
import os
import site
import sys

sys.path.append(site.getusersitepackages())
import numpy as np
from PIL import Image
from scipy import ndimage

N, SIDE = 1024, 9216.0
SHARE = 0.24                # of the land in shadow (photographs of the valley under such clouds: a fifth to a third)


def noise(cells, seed):
    """Smooth tileable noise with so many cells across the picture."""
    rng = np.random.default_rng(seed)
    grid = rng.normal(size=(cells, cells))
    return ndimage.zoom(np.pad(grid, 3, mode="wrap"), N / cells, order=3, mode="nearest", grid_mode=True)[int(3 * N / cells):, int(3 * N / cells):][:N, :N]


def main():
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    # Where the clouds stand (a kilometre or two apart, in loose streets), and how ragged their outline is.
    place = 1.0 * noise(7, 11) + 0.55 * noise(13, 12)
    ragged = 0.42 * noise(29, 13) + 0.26 * noise(61, 14) + 0.15 * noise(127, 15)
    height = place / place.std() + 0.95 * ragged / ragged.std() * (0.45 + 0.55 * ndimage.gaussian_filter((place > np.quantile(place, 0.6)).astype(float), 20, mode="wrap"))
    edge = np.quantile(height, 1.0 - SHARE)
    depth = np.clip((height - edge) / (height.max() - edge), 0.0, 1.0)
    # A cloud's rim is thin and lets much through, its middle little; the sun's own width softens the edge by some fifteen metres, the cloud's haze by more.
    through = 0.12 + 0.88 * np.exp(-9.0 * depth)
    through = ndimage.gaussian_filter(through, 2.6, mode="wrap")
    Image.fromarray((through * 255.0 + 0.5).astype(np.uint8), "L").save(os.path.join(out, "shadows.png"))
    json.dump({"side": SIDE, "share": float((through < 0.6).mean()), "mean": float(through.mean())}, open(os.path.join(out, "shadows.json"), "w"), indent=1)
    print(f"in shadow {100 * (through < 0.6).mean():.0f} %, mean sun {through.mean():.2f}, darkest {through.min():.2f}")
    if len(sys.argv) > 2:
        Image.fromarray((np.tile(through, (2, 2)) * 255).astype(np.uint8), "L").resize((1024, 1024)).save(sys.argv[2])


if __name__ == "__main__":
    main()
