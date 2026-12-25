"""The far land on 8 m cells: heights, light and the satellite's reflectances in the game's frame, for range_colour.py and range_mesh.py.

Usage: python -I range_prep.py        reads work/real4.npy and _src/s2_20220721; writes work/prep_<layer>.npy (6144 x 6144, rows = z, columns = x)

h, gx, gz    height and slopes, metres (over 16 m)
sky          the share of the sky a cell sees
shade_s2     how much of the satellite's sun a cell sees past the mountains round it (0..1)
shade_air    the same for the aerial photographs' sun
B02 .. B11   surface reflectance as the satellite's processor gives it (its light still in), uint16, 10000 = 1
"""
import json
import math
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from range_lib import *
from range_land import SIDE
from scipy import ndimage

M = 2 * SIDE // 8
CENTRES = (np.arange(M) + 0.5) * 8.0 - SIDE


def sun_vector(azimuth, elevation):
    """Towards a sun given as on a map, in the game's axes."""
    a, e = math.radians(azimuth), math.radians(elevation)
    east, north = math.sin(a) * math.cos(e), math.cos(a) * math.cos(e)
    return np.array([-east, math.sin(e), north])


def scene_sun():
    p = json.load(open(os.path.join(SRC, "s2_20220721", "scene.json")))["properties"]
    return sun_vector(p["view:sun_azimuth"], p["view:sun_elevation"])


# The aerial photographs' sun, found by turning a sun round the lidar's slopes until the shading fitted the photographs best (they give no time of day).
AIR_SUN = (154.0, 57.0)
# Where the pictures lie against the lidar, metres (x, z), from correlating them patch by patch; the satellite's drifts a little across the square.
AIR_SHIFT = (1.5, 3.0)


def s2_shift(x):
    return -0.2 + 0.00017 * np.asarray(x), 7.7


def save(name, array):
    np.save(os.path.join(WORK, f"prep_{name}.npy"), array)


def load(name, mode="r"):
    return np.load(os.path.join(WORK, f"prep_{name}.npy"), mmap_mode=mode)


def main():
    t0 = time.time()
    real = np.load(os.path.join(WORK, "real4.npy"), mmap_mode="r")
    h = np.empty((M, M), np.float32)
    for r in range(0, M, 512):
        piece = np.asarray(real[2 * r:2 * (r + 512) + 1])              # the cells' centres are the odd nodes
        piece = ndimage.convolve1d(ndimage.convolve1d(piece, [0.25, 0.5, 0.25], axis=0), [0.25, 0.5, 0.25], axis=1)
        h[r:r + 512] = piece[1::2, 1::2]
    save("h", h)
    gz, gx = np.gradient(h, 8.0)
    save("gx", gx.astype(np.float32)), save("gz", gz.astype(np.float32))
    print(f"heights and slopes {time.time() - t0:.0f} s", flush=True)
    s = scene_sun()
    save("shade_s2", cast_shadow(h, 8.0, float(s[0]), float(s[1]), float(s[2]), 6000.0, 3.0))
    s = sun_vector(*AIR_SUN)
    save("shade_air", cast_shadow(h, 8.0, float(s[0]), float(s[1]), float(s[2]), 6000.0, 3.0))
    save("sky", sky_view(h, 8.0, 16, 6000.0))
    print(f"light {time.time() - t0:.0f} s", flush=True)
    folder, index = folder_index("s2_20220721")
    dx, dz = s2_shift(CENTRES)
    e, n = map_coords(CENTRES + dx, CENTRES + dz, 32612)
    for band in ("B02", "B03", "B04", "B08", "B11"):
        m, a = index[band], np.load(os.path.join(folder, band + ".npy")).astype(np.float32)
        r, c = ((m["y0"] - n) / m["dy"] - 0.5).astype(np.float32), ((e - m["x0"]) / m["dx"] - 0.5).astype(np.float32)
        out = np.empty((M, M), np.float32)
        (bilinear if band == "B11" else bicubic)(a, r, c, out)
        save(band, np.clip(out + 0.5, 0, 20000).astype(np.uint16))
    print(f"bands {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
