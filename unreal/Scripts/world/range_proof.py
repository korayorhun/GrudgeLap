"""The far land's proof: Blender's pictures (range_blender.py) with the true air and the sky put before them, each over a real photograph of the same directions.

Usage: python -I range_proof.py cameras <cameras.json> [name ...]        the cameras for range_blender.py (range_quick.py's VIEWS)
       python -I range_proof.py sheets <Blender's folder> <out folder> <poses.json> <photographs' folder> [--exposure 1.5]

poses.json: per photograph its eye, yaw, pitch, roll (radians, yaw from east towards south in the game's axes), focal length in pixels and size, found from the
peaks' places in it. The photograph is turned into the render's own camera, so that every direction falls on the same pixel of both.
"""
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from range_lib import *
import range_air
from range_quick import VIEWS
from scipy import ndimage
from PIL import Image, ImageDraw

PAIRS = {"start": "road", "start_tele": "aerial_se", "speed": "road", "speed_tele": "road", "stunt": "shed", "stunt_tele": "shed", "ventre": "rainbow", "ventre_tele": "rainbow"}


def compose(folder, name, exposure):
    eye, look, fov = VIEWS[name]
    light = np.load(os.path.join(folder, name + "_light.npy")).astype(np.float64)
    place = np.load(os.path.join(folder, name + "_position.npy")).astype(np.float64)
    h, w = light.shape[:2]
    d, _ = range_air.rays(w, h, fov, eye, look)
    alpha = np.clip(light[..., 3:4], 0, 1)
    distance = np.linalg.norm(place - np.array(eye), axis=-1)
    known = np.abs(place).max(-1) > 1e-3
    # Along the skyline the place is one sample's, the light many samples': what has light but no place takes its neighbour's.
    index = ndimage.distance_transform_edt(~known, return_distances=False, return_indices=True)
    distance = np.where(known, distance, distance[tuple(index)])
    clean = light[..., :3] / np.maximum(alpha, 1e-4)
    land = range_air.air(clean, distance, d, eye[1])
    sky = range_air.air(np.zeros_like(clean), np.full((h, w), np.inf), d, eye[1])
    picture = land * alpha + sky * (1 - alpha)
    return range_air.film(picture, exposure), d


def through(photo, pose, d):
    """The photograph's colours in the render's directions; NaN beside it."""
    a = np.asarray(photo).astype(np.float32) / 255.0
    yaw, pitch, roll = pose["yaw"], pose["pitch"], pose["roll"]
    f = np.array([math.cos(pitch) * math.cos(yaw), math.sin(pitch), math.cos(pitch) * math.sin(yaw)])
    r = np.cross(f, [0.0, 1.0, 0.0])
    r /= np.linalg.norm(r)
    u = np.cross(r, f)
    r, u = r * math.cos(roll) + u * math.sin(roll), u * math.cos(roll) - r * math.sin(roll)
    k = a.shape[1] / pose["W"]
    z = d @ f
    x, y = pose["f"] * k * (d @ r) / z + a.shape[1] / 2 - 0.5, a.shape[0] / 2 - 0.5 - pose["f"] * k * (d @ u) / z
    inside = (z > 0) & (x > 0) & (y > 0) & (x < a.shape[1] - 1) & (y < a.shape[0] - 1)
    out = np.stack([bicubic(np.ascontiguousarray(a[..., c]), y.astype(np.float32), x.astype(np.float32), np.empty(x.shape, np.float32)) for c in range(3)], -1)
    return np.where(inside[..., None], np.clip(out, 0, 1), np.nan)


def sheets(folder, out, poses, photos, exposure):
    os.makedirs(out, exist_ok=True)
    for name in VIEWS:
        if not os.path.exists(os.path.join(folder, name + "_light.npy")):
            continue
        picture, d = compose(folder, name, exposure)
        eight = lambda a: Image.fromarray((np.nan_to_num(np.clip(a, 0, 1), nan=0.0) * 255 + 0.5).astype(np.uint8))
        eight(picture).save(os.path.join(out, name + ".png"))
        key = PAIRS.get(name)
        if key not in poses:
            continue
        real = through(Image.open(os.path.join(photos, key + ".jpg")).convert("RGB"), poses[key], d)
        # The band both show: the photograph's rows and columns with anything in them, the land and some sky.
        seen = np.isfinite(real[..., 0])
        rows, cols = np.flatnonzero(seen.any(1)), np.flatnonzero(seen.any(0))
        r0, r1, c0, c1 = rows[0], rows[-1] + 1, cols[0], cols[-1] + 1
        horizon = int(np.argmin(np.abs(d[:, d.shape[1] // 2, 1] + 0.01)))
        tall = 15.0 if VIEWS[name][2] < 20 else 12.0
        per = d.shape[0] / VIEWS[name][2]
        r0, r1 = max(r0, int(horizon - tall * per)), min(r1, int(horizon + 1.2 * per))
        a, b = eight(picture[r0:r1, c0:c1]), eight(real[r0:r1, c0:c1])
        sheet = Image.new("RGB", (a.width, 2 * a.height + 8), (128, 128, 128))
        sheet.paste(a, (0, 0)), sheet.paste(b, (0, a.height + 8))
        draw = ImageDraw.Draw(sheet)
        draw.text((8, 6), f"{name}: Blender, the range meshes, true air", fill=(255, 255, 0))
        draw.text((8, a.height + 14), f"photograph ({key})", fill=(255, 255, 0))
        sheet.save(os.path.join(out, f"pair_{name}.jpg"), quality=92)
        print(name, sheet.size)


if __name__ == "__main__":
    if sys.argv[1] == "cameras":
        names = sys.argv[3:] or list(VIEWS)
        json.dump({k: VIEWS[k] for k in names}, open(sys.argv[2], "w"), indent=1)
    else:
        rest = sys.argv[6:]
        sheets(sys.argv[2], sys.argv[3], json.load(open(sys.argv[4])), sys.argv[5], float(rest[1]) if rest else 1.5)
