"""Mean linear colours of forest, rock and snow: in the texture, and as two photographs show them from their own places, beside the same pixels drawn with the texture.

Usage: python -I range_measure.py <poses.json> <photographs' folder> <out.json> [photograph ...]

A photograph has its camera's exposure and curve and the air of its day; so it is compared as it stands (sRGB undone, scaled so that the mean rock's green
agrees) with the drawn land seen through clear air from the same place, class by class of the same pixels.
"""
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from range_colour import *
import range_air
import range_quick


def rays_of(pose, w, h):
    yaw, pitch, roll, f = pose["yaw"], pose["pitch"], pose["roll"], pose["f"] * w / pose["W"]
    a = np.array([math.cos(pitch) * math.cos(yaw), math.sin(pitch), math.cos(pitch) * math.sin(yaw)])
    r = np.cross(a, [0.0, 1.0, 0.0])
    r /= np.linalg.norm(r)
    u = np.cross(r, a)
    r, u = r * math.cos(roll) + u * math.sin(roll), u * math.cos(roll) - r * math.sin(roll)
    d = a + ((np.arange(w) + 0.5 - w / 2) / f)[None, :, None] * r - ((np.arange(h) + 0.5 - h / 2) / f)[:, None, None] * u
    return d / np.linalg.norm(d, axis=-1, keepdims=True)


def main():
    poses, photos, out = json.load(open(sys.argv[1])), sys.argv[2], sys.argv[3]
    land = range_quick.Land()
    kind = np.load(os.path.join(WORK, "class.npy"), mmap_mode="r")
    result = {}
    for name in sys.argv[4:] or ["aerial_se", "road"]:
        pose = poses[name]
        w = 1920
        h = round(w * pose["H"] / pose["W"])
        d = rays_of(pose, w, h)
        keep, parts = range_air.rays, {}
        range_air.rays = lambda *a: (d, None)
        drawn = land.picture(pose["eye"], None, math.degrees(2 * math.atan(pose["H"] / 2 / pose["f"])), w, h, 1, parts=parts)
        range_air.rays = keep
        photo = to_linear(np.asarray(Image.open(os.path.join(photos, name + ".jpg")).convert("RGB").resize((w, h), Image.LANCZOS)).astype(np.float32) / 255.0)
        both = [Image.fromarray((np.clip(a, 0, 1) * 255 + 0.5).astype(np.uint8)) for a in (range_air.film(drawn), to_srgb(photo))]
        sheet = Image.new("RGB", (w, 2 * h + 8))
        sheet.paste(both[0], (0, 0)), sheet.paste(both[1], (0, h + 8))
        sheet.save(os.path.splitext(out)[0] + f"_{name}.jpg", quality=93)
        x, z, t = parts["x"], parts["z"], parts["distance"]
        ok = np.isfinite(t) & (t > 5000) & (np.abs(np.nan_to_num(x)) < SQUARE - 50) & (np.abs(np.nan_to_num(z)) < SQUARE - 50)
        r, c = ((np.nan_to_num(z) + SIDE) / 8).astype(int).clip(0, M - 1), ((np.nan_to_num(x) + SIDE) / 8).astype(int).clip(0, M - 1)
        k = np.asarray(kind)[r, c]
        height = np.asarray(load("h"))[r, c]
        # Pure pixels only, away from edges: a photograph's peaks stand a few pixels beside the model's.
        masks = {"forest": (k[..., 2] > 215) & (height < 900), "rock": (k[..., 1] > 225) & (height > 800), "snow": k[..., 0] > 215}
        table = {}
        for label, m in masks.items():
            m = ndimage.binary_erosion(m & ok, iterations=2 if label != "snow" else 3)
            if m.sum() < 60:
                continue
            table[label] = {"pixels": int(m.sum()), "photograph": photo[m].mean(0), "drawn": drawn[m].mean(0), "texture": parts["base"][m].mean(0)}
        # How rough rock and woods look, by scale: the spread of its brightness (log) between Gaussian radii of 1, 2, 4, 8, 16 pixels, photograph and drawn.
        rough = {}
        for what in ("rock", "forest"):
            here = masks[what] & ok
            inner = here & (ndimage.gaussian_filter(here.astype(np.float32), 8.0) > 0.8)
            if inner.sum() < 500:
                continue
            for label, a in (("photograph", photo), ("drawn", drawn)):
                v = np.log(np.maximum(np.nan_to_num(np.asarray(a)), 0.003) @ np.array([0.21, 0.72, 0.07]))
                v = np.where(here, v, v[here].mean()).astype(np.float32)
                levels = [ndimage.gaussian_filter(v, q) if q else v for q in (0, 1, 2, 4, 8, 16)]
                rough[f"{what}, {label}"] = [round(float((p - q)[inner].std()), 3) for p, q in zip(levels, levels[1:])]
                print(f"{name:10s} roughness of the {what}, {label:10s} {rough[f'{what}, {label}']}")
        scale = table["rock"]["drawn"][1] / table["rock"]["photograph"][1]
        for label, v in table.items():
            v["photograph"] = v["photograph"] * scale
            result.setdefault(name, {})[label] = {a: (b if isinstance(b, int) else [round(float(q), 4) for q in b]) for a, b in v.items()}
            result[name]["roughness by scale"] = rough
            print(f"{name:10s} {label:7s} {v['pixels']:7d} px  photograph {np.round(v['photograph'], 3)}  drawn {np.round(v['drawn'], 3)}  base colour {np.round(v['texture'], 3)}")
    json.dump(result, open(out, "w"), indent=1)


if __name__ == "__main__":
    main()
