"""The bark of the conifers from CC0 scans (conifer_fetch.py) -> Import/World/Conifer/textures/bark_<lodgepole|spruce|dead>_{basecolor,normal,orm}.jpg
and bark_<name>_height.npy (for the relief of the stems).

lodgepole: ambientCG Bark014 (narrow plates of a pine), moss taken out, its orange held back, dark lichen patches laid over; 0.70 m wide.
spruce:    ambientCG Bark004 (loose grey scales), pushed towards the reddish grey of an Engelmann spruce; 0.46 m wide.
dead:      Poly Haven rough_wood (silver grey, checked along the grain), turned so that the grain runs up; 0.80 m wide.
orm: red ambient occlusion, green roughness, blue 0."""
import os

import numpy as np
from PIL import Image
from scipy import ndimage

from conifer_palette import linear, srgb

SIZE = 2048
# picture, metres it covers (around, along), real depth of its relief in metres
METRES = {"lodgepole": (0.70, 0.70, 0.010), "spruce": (0.46, 0.46, 0.010), "dead": (0.80, 0.80, 0.008)}


def load(path, grey=False):
    im = Image.open(path)
    if grey:
        if im.mode.startswith("I"):
            a = np.asarray(im, np.float32)
            return a / max(a.max(), 1.0)
        return np.asarray(im.convert("L"), np.float32) / 255
    return np.asarray(im.convert("RGB"), np.float32) / 255


def smooth(a, s):
    return ndimage.gaussian_filter(a, s if a.ndim == 2 else (s, s, 0), mode="wrap")


def field(size, seed):
    """Smooth tileable noise, mean 0, deviation 1, lumps of `size` pixels (tuple: down, across)."""
    r = np.random.default_rng(seed).normal(size=(SIZE // 4, SIZE // 4)).astype(np.float32)
    r = ndimage.gaussian_filter(r, tuple(s / 4 for s in (size if isinstance(size, tuple) else (size, size))), mode="wrap")
    r = np.asarray(Image.fromarray(np.pad(r, 2, mode="wrap")).resize((SIZE + 16, SIZE + 16), Image.BICUBIC))[8:-8, 8:-8]
    return (r - r.mean()) / r.std()


def levels(c, mean, contrast=1.0, colour=1.0):
    """Brings a linear picture to the wanted mean albedo; contrast and colour work round the mean."""
    lum = c @ np.array([0.30, 0.59, 0.11], np.float32)
    grey = lum[..., None]
    c = np.maximum(grey + (c - grey) * colour, 0.001)
    m = np.exp(np.log(c).mean((0, 1)))
    c = m * (c / m) ** contrast
    return np.clip(c * (np.array(mean, np.float32) / c.mean((0, 1))), 0.004, 0.75)


def save(folder, name, colour, normal, ao, rough, height):
    os.makedirs(folder, exist_ok=True)
    Image.fromarray((np.clip(srgb(colour), 0, 1) * 255 + 0.5).astype(np.uint8)).save(os.path.join(folder, f"bark_{name}_basecolor.jpg"), quality=92, subsampling=0)
    Image.fromarray((np.clip(normal, 0, 1) * 255 + 0.5).astype(np.uint8)).save(os.path.join(folder, f"bark_{name}_normal.jpg"), quality=92, subsampling=0)
    orm = np.stack([ao, rough, np.zeros_like(ao)], -1)
    Image.fromarray((np.clip(orm, 0, 1) * 255 + 0.5).astype(np.uint8)).save(os.path.join(folder, f"bark_{name}_orm.jpg"), quality=92)
    h = np.asarray(Image.fromarray(height.astype(np.float32)).resize((512, 512), Image.BOX))
    lo, hi = np.percentile(h, (1, 99))
    np.save(os.path.join(folder, f"bark_{name}_height.npy"), np.clip((h - lo) / (hi - lo), 0, 1).astype(np.float32))
    print(f"bark_{name}: mean albedo {np.round(colour.mean((0, 1)), 3)}, roughness {rough.mean():.2f}", flush=True)


def ambient(src, name):
    f = os.path.join(src, name, f"{name}_2K-JPG_")
    return linear(load(f + "Color.jpg")), load(f + "NormalGL.jpg"), load(f + "AmbientOcclusion.jpg", True), load(f + "Roughness.jpg", True), load(f + "Displacement.jpg", True)


def lodgepole(src, out):
    c, n, ao, r, h = ambient(src, "Bark014")
    # moss is green: turn it into the grey of its own brightness
    lum = c.mean(-1, keepdims=True)
    green = np.clip((c[..., 1:2] - 0.92 * c[..., 0:1]) / (lum + 1e-3) * 5, 0, 1)
    c = c * (1 - green) + lum * np.array([1.06, 1.0, 0.92], np.float32) * green
    c = levels(c, (0.195, 0.150, 0.112), 0.80, 0.62)
    # the outer flakes stay grey, dark lichen and wet streaks run down
    dark = np.clip(field((150, 45), 1) * 0.5 + field(26, 2) * 0.35 - 0.62, 0, 1)
    grey = np.clip(field((110, 60), 3) * 0.6 + field(20, 4) * 0.4 + 0.1, 0, 1)
    c = c * (1 - 0.62 * dark[..., None]) * (1 - grey[..., None] * 0.55) + (c.mean(-1, keepdims=True) * np.array([1.02, 1.0, 0.95], np.float32)) * grey[..., None] * 0.55 * (1 - 0.62 * dark[..., None])
    c = levels(c, (0.185, 0.145, 0.108))
    save(out, "lodgepole", c, n, 0.35 + 0.65 * ao, np.clip(0.80 + 0.25 * (r - r.mean()), 0.6, 0.98), h)


def spruce(src, out):
    c, n, ao, r, h = ambient(src, "Bark004")
    c = levels(c, (0.150, 0.124, 0.104), 0.90, 0.42)
    warm = np.clip(field((120, 50), 5) * 0.5 + field(24, 6) * 0.4, -1, 1)[..., None]
    c = np.clip(c * (1 + warm * np.array([0.16, 0.05, -0.03], np.float32)) * (1 + 0.14 * field(200, 7)[..., None]), 0.004, 0.7)
    save(out, "spruce", levels(c, (0.150, 0.124, 0.104)), n, 0.35 + 0.65 * ao, np.clip(0.82 + 0.25 * (r - r.mean()), 0.6, 0.98), h)


def dead(src, out):
    f = os.path.join(src, "rough_wood", "rough_wood_")
    c, n, ao, r, h = linear(load(f + "diff_2k.jpg")), load(f + "nor_gl_2k.jpg"), load(f + "ao_2k.jpg", True), load(f + "rough_2k.jpg", True), load(f + "disp_2k.jpg", True)
    c = levels(c, (0.265, 0.250, 0.226), 0.85, 0.7)
    left = np.clip(field((160, 40), 8) * 0.6 + field((40, 14), 9) * 0.5 - 0.9, 0, 1)[..., None]       # where bark still clings
    c = c * (1 - left) + c.mean(-1, keepdims=True) * np.array([0.62, 0.50, 0.40], np.float32) * left
    save(out, "dead", levels(c, (0.262, 0.246, 0.222)), n, 0.35 + 0.65 * ao, np.clip(0.84 + 0.25 * (r - r.mean()), 0.65, 0.98), h)


ALL = {"lodgepole": lodgepole, "spruce": spruce, "dead": dead}
