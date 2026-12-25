"""How bright and which colour the meadow looks from the driver's eye, far away: the reflectance a flat ground texture needs to pass for the grass beyond it.

Usage: python cover_means.py <work folder> [kind ...]        kinds: tall, dry, low, mown, far_tall, far_dry
Renders fields of the finished patches with cover_look.py (small telephoto pictures, linear light) towards the sun, away from it and to both sides, from 1.2 m above the ground, and divides them by a
plain ground's radiance. Writes means.json there. Blender and ffmpeg must be on this machine; one graphics job at a time is the caller's business."""
import json
import math
import os
import subprocess
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
COVER = os.path.normpath(os.path.join(HERE, "..", "..", "Import", "World", "Cover")).replace("\\", "/")
BLENDER = os.environ.get("GLP_BLENDER", "C:/_app/_tools/blender-4.5.15/blender.exe")
EYE, CANOPY = 1.2, {"tall": 0.42, "dry": 0.20, "low": 0.22, "mown": 0.12}
SUN = (-0.431, 0.591)
FOV = {20: 4.0, 60: 1.4, 150: 0.6}
WIDE, HIGH = 320, 160


def ground(kind):
    """The soil under the grass: Poly Haven's forrest_ground_03 (cover_fetch.py), scaled to a mean albedo of (0.160, 0.120, 0.074) under meadow and (0.191, 0.142, 0.090) between bunchgrass."""
    path = f"{COVER}/textures/forrest_ground_03/forrest_ground_03"
    return {"diffuse": path + "_diff_4k.jpg", "normal": path + "_nor_gl_4k.jpg", "tile": [2.0, 2.0], "tint": (0.55, 0.63, 0.64) if kind == "dry" else (0.46, 0.53, 0.53)}


def read_exr(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-f", "rawvideo", "-pix_fmt", "gbrpf32le", "-"], capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
    a = np.frombuffer(raw, "<f4").reshape(3, HIGH, WIDE)
    return np.stack([a[2], a[0], a[1]], -1)


def render(scene, path, samples):
    json.dump(scene, open(path + ".json", "w"))
    done = subprocess.run([BLENDER, "--background", "--factory-startup", "--python", os.path.join(HERE, "cover_look.py"), "--", path + ".json", path + ".exr", "--exr", "1", "--samples", str(samples), "--res", f"{WIDE}x{HIGH}", "--denoise", "0"],
                          capture_output=True, text=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if "Error" in done.stdout or done.returncode:
        sys.exit(done.stdout[-1500:])


def main():
    work, kinds = sys.argv[1], sys.argv[2:] or ["tall", "dry", "low", "mown", "far_tall", "far_dry"]
    os.makedirs(work, exist_ok=True)
    names = [n for n in sorted(os.listdir(COVER)) if n.endswith(".glb")]
    s = np.array(SUN) / np.hypot(*SUN)
    way = {"to_sun": s, "from_sun": -s, "left": np.array([-s[1], s[0]]), "right": np.array([s[1], -s[0]])}
    flat = {"flat": 0.18, "cameras": [{"name": "f", "eye": [0, 0, 2], "look": [0, 5, 0], "fov": 20}]}
    render(flat, os.path.join(work, "flat"), 16)
    grey = read_exr(os.path.join(work, "flat.exr")).reshape(-1, 3).mean(0) / 0.18
    result = json.load(open(os.path.join(work, "means.json"))) if os.path.exists(os.path.join(work, "means.json")) else {}
    for kind in kinds:
        far, sort = kind.startswith("far"), kind.split("_")[-1]
        files = [f"{COVER}/{n}" for n in names if n.startswith(("far_" if far else "meadow_") + sort)]
        reach = CANOPY[sort]
        cameras = [{"name": f"{w}_{d}", "eye": [0, 0, EYE], "look": [float(v[0] * d), float(v[1] * d), reach], "fov": FOV[d]} for w, v in way.items() for d in ((60, 150) if far else (20, 60))]
        lattice = {"glbs": files, "spacing": 4.0 if far else 2.0, "box": [-300, 300, -300, 300] if far else [-110, 110, -110, 110], "range": [30, 290] if far else [4, 105], "tint": 0.05}
        render({"ground": {"size": 900, "scan": ground(sort)}, "lattice": [lattice], "cameras": cameras}, os.path.join(work, kind), 64)
        table = {}
        for c in cameras:
            w, d = c["name"].rsplit("_", 1)
            d = int(d)
            picture = read_exr(os.path.join(work, f"{kind}_{c['name']}.exr")) / grey
            pitch = math.atan((reach - EYE) / d)
            row = [HIGH / 2 - math.tan(math.atan((reach - EYE) / x) - pitch) / math.tan(math.radians(c["fov"] / 2)) * HIGH / 2 for x in (d * 1.1, d * 0.91)]
            a, b = int(row[0]), max(int(row[1]), int(row[0]) + 2)
            table.setdefault(d, {})[w] = picture[a:b].reshape(-1, 3).mean(0)
        for d, ways in table.items():
            mean = np.mean(list(ways.values()), 0)
            result.setdefault(kind, {})[str(d)] = {"mean_linear": [round(float(v), 4) for v in mean], **{w: [round(float(v), 4) for v in q] for w, q in ways.items()}}
            print(f"{kind:9s} {d:4d} m  mean ({mean[0]:.3f} {mean[1]:.3f} {mean[2]:.3f})  R/G {mean[0] / mean[1]:.2f} B/G {mean[2] / mean[1]:.2f}   " + "  ".join(f"{w} ({q[0]:.3f} {q[1]:.3f} {q[2]:.3f})" for w, q in ways.items()), flush=True)
    json.dump(result, open(os.path.join(work, "means.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
