"""The palette of the conifers: one row of 4 pixels per species and part, 64 columns from one kind of individual to the other.
Colours are linear albedo, set from needle spectra and from photographs taken around Jackson Hole. The aspen rows are those of
the package "woody" (its own palette), so that a patch of aspen wood needs no second picture.
Needle rows: 0 old needles in the shade, 0.35 the usual, 0.7 light, 0.9 this June's shoots, from 0.955 on yellowing, brown and dead."""
import json
import os
import struct
import zlib

import numpy as np

# part: ((place 0..1, (r, g, b) linear), ...)
ROWS = {
    "lodgepole_needle": ((0.0, (0.046, 0.059, 0.028)), (0.35, (0.071, 0.089, 0.041)), (0.7, (0.100, 0.122, 0.055)), (0.9, (0.150, 0.180, 0.071)), (0.955, (0.250, 0.200, 0.064)), (0.975, (0.225, 0.115, 0.046)), (1.0, (0.120, 0.062, 0.034))),
    "spruce_needle": ((0.0, (0.058, 0.081, 0.042)), (0.35, (0.088, 0.119, 0.055)), (0.7, (0.121, 0.160, 0.070)), (0.9, (0.179, 0.233, 0.077)), (0.955, (0.210, 0.170, 0.066)), (0.975, (0.190, 0.102, 0.045)), (1.0, (0.105, 0.058, 0.034))),
    "fir_needle": ((0.0, (0.054, 0.076, 0.037)), (0.35, (0.082, 0.115, 0.050)), (0.7, (0.113, 0.157, 0.065)), (0.9, (0.175, 0.235, 0.073)), (0.955, (0.210, 0.150, 0.056)), (0.975, (0.205, 0.094, 0.036)), (1.0, (0.110, 0.055, 0.030))),
    "lodgepole_twig": ((0.0, (0.135, 0.120, 0.102)), (0.4, (0.165, 0.135, 0.105)), (0.75, (0.200, 0.138, 0.085)), (1.0, (0.225, 0.150, 0.078))),
    "spruce_twig": ((0.0, (0.110, 0.096, 0.080)), (0.4, (0.142, 0.115, 0.088)), (0.75, (0.190, 0.135, 0.085)), (1.0, (0.215, 0.150, 0.082))),
    "dead_twig": ((0.0, (0.330, 0.315, 0.290)), (0.35, (0.235, 0.220, 0.198)), (0.7, (0.150, 0.132, 0.112)), (1.0, (0.105, 0.080, 0.060))),
    "cone": ((0.0, (0.170, 0.158, 0.140)), (0.35, (0.200, 0.150, 0.100)), (0.7, (0.315, 0.215, 0.115)), (1.0, (0.150, 0.082, 0.050))),
    "bark_lodgepole": ((0.0, (0.130, 0.115, 0.100)), (0.5, (0.185, 0.145, 0.108)), (1.0, (0.250, 0.170, 0.105))),
    "bark_spruce": ((0.0, (0.115, 0.104, 0.092)), (0.5, (0.155, 0.128, 0.106)), (1.0, (0.200, 0.150, 0.115))),
    "bark_dead": ((0.0, (0.360, 0.345, 0.318)), (0.5, (0.265, 0.250, 0.226)), (1.0, (0.165, 0.145, 0.122))),
    "aspen_leaf": ((0.0, (0.082, 0.108, 0.048)), (0.35, (0.099, 0.128, 0.046)), (0.7, (0.127, 0.160, 0.046)), (0.92, (0.181, 0.205, 0.052)), (0.97, (0.36, 0.30, 0.05)), (1.0, (0.20, 0.12, 0.05))),
    "aspen_twig": ((0.0, (0.430, 0.420, 0.330)), (0.45, (0.300, 0.285, 0.215)), (0.75, (0.150, 0.120, 0.085)), (1.0, (0.140, 0.085, 0.050))),
    "aspen_bark": ((0.0, (0.200, 0.195, 0.165)), (0.5, (0.400, 0.395, 0.320)), (1.0, (0.520, 0.510, 0.420))),
}
# Whole shoots as the far trees show them: needles shade one another, so a shoot is darker than a needle. The factors are measured (near and far tree drawn
# from the same distance, conifer_patch.py), with a gloss of 0.10 for far shoots against 0.35 for needles: large triangles would shine where needles hide one another.
# (0.91: the lodgepole's kept more of its red and blue than of its green, and the woods on the hills stood in grey and cream streaks.
# 0.93: so did the aspen's (1.32, 1.11, 1.55): cream woods at 400 m beside green trees of the same kind. These bring the patches to the near trees' green, measured in the game's pictures.
# 0.98: and then too green: red over green 0.66 to 0.78 in the pictures, where the near pines stand at 0.87 to 0.90 and photographs of sunlit belts of pine and spruce at 0.84 to 0.91. An eighth more red, and
# as much less green as keeps their light.)
SHOOT = {"lodgepole": (0.62, 0.554, 0.52), "spruce": (0.55, 0.446, 0.508), "fir": (0.50, 0.421, 0.365), "aspen": (0.68, 0.71, 0.72)}
for _k, _f in SHOOT.items():
    ROWS[_k + "_far"] = tuple((p, tuple(c * f for c, f in zip(rgb, _f))) for p, rgb in ROWS[_k + ("_leaf" if _k == "aspen" else "_needle")])
NAMES = list(ROWS)
WIDTH, HEIGHT = 64, 128                      # 32 places of 4 rows; the spare ones repeat the last row
assert len(NAMES) * 4 <= HEIGHT


def row_v(name):
    return (NAMES.index(name) * 4 + 2) / HEIGHT


def table():
    """(HEIGHT, WIDTH, 3) linear colours."""
    x = (np.arange(WIDTH) + 0.5) / WIDTH
    t = np.zeros((HEIGHT, WIDTH, 3))
    for i, n in enumerate(NAMES):
        k = ROWS[n]
        for c in range(3):
            t[i * 4:i * 4 + 4, :, c] = np.interp(x, [a[0] for a in k], [a[1][c] for a in k])
    t[len(NAMES) * 4:] = t[len(NAMES) * 4 - 1]
    return t


def srgb(a):
    return np.where(a <= 0.0031308, 12.92 * a, 1.055 * np.maximum(a, 1e-9) ** (1 / 2.4) - 0.055)


def linear(a):
    return np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)


def write(folder):
    a = (np.clip(srgb(table()), 0, 1) * 255 + 0.5).astype(np.uint8)
    h, w, _ = a.shape
    raw = b"".join(b"\0" + a[y].tobytes() for y in range(h))

    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, "conifer_palette.png"), "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + chunk(b"sRGB", b"\0") + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))
    with open(os.path.join(folder, "conifer_palette.json"), "w", encoding="utf-8") as f:
        json.dump({"picture": "conifer_palette.png", "width": w, "height": h, "row_pixels": 4,
                   "u": "variation between individuals and needles, 0..1 (needles: 0 old and shaded, 0.9 this June's shoots, from 0.955 on yellow, brown, dead; twigs: 0 old bark, 1 young shoot; dead twigs and dead bark: 0 silver grey, 1 dark)",
                   "rows": {n: {"row": i, "v": row_v(n)} for i, n in enumerate(NAMES)}}, f, indent=1)
