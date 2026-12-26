"""The palette of the woody plants: one row of 4 pixels per species and part, 64 columns from one kind of individual to the other.
Colours are linear albedo, set from leaf spectra and from photographs taken around Jackson Hole."""
import json, os, struct, sys, zlib
import numpy as np

# part: ((place 0..1, (r, g, b) linear), ...)
ROWS = {
    "sage_leaf": ((0.0, (0.372, 0.398, 0.272)), (0.30, (0.328, 0.358, 0.226)), (0.65, (0.258, 0.296, 0.158)), (0.88, (0.306, 0.304, 0.146)), (0.95, (0.32, 0.265, 0.13)), (1.0, (0.22, 0.155, 0.085))),
    "sage_twig": ((0.0, (0.120, 0.100, 0.082)), (0.4, (0.185, 0.160, 0.130)), (0.75, (0.270, 0.240, 0.190)), (1.0, (0.330, 0.310, 0.230))),
    "sage_stalk": ((0.0, (0.400, 0.330, 0.220)), (0.5, (0.330, 0.250, 0.150)), (1.0, (0.180, 0.115, 0.065))),
    "rabbit_leaf": ((0.0, (0.190, 0.225, 0.125)), (0.4, (0.166, 0.207, 0.092)), (0.75, (0.192, 0.230, 0.084)), (0.93, (0.27, 0.255, 0.10)), (1.0, (0.27, 0.20, 0.10))),
    "rabbit_stem": ((0.0, (0.150, 0.125, 0.095)), (0.35, (0.260, 0.240, 0.190)), (0.7, (0.250, 0.275, 0.185)), (1.0, (0.200, 0.250, 0.120))),
    "rabbit_head": ((0.0, (0.440, 0.370, 0.260)), (0.6, (0.340, 0.260, 0.160)), (1.0, (0.200, 0.135, 0.080))),
    "willow_leaf": ((0.0, (0.118, 0.150, 0.085)), (0.35, (0.098, 0.133, 0.054)), (0.7, (0.128, 0.170, 0.054)), (0.92, (0.190, 0.212, 0.060)), (0.97, (0.34, 0.29, 0.06)), (1.0, (0.22, 0.14, 0.05))),
    "willow_stem": ((0.0, (0.130, 0.110, 0.085)), (0.4, (0.180, 0.135, 0.080)), (0.75, (0.210, 0.140, 0.060)), (1.0, (0.170, 0.075, 0.040))),
    "aspen_leaf": ((0.0, (0.082, 0.108, 0.048)), (0.35, (0.099, 0.128, 0.046)), (0.7, (0.127, 0.160, 0.046)), (0.92, (0.181, 0.205, 0.052)), (0.97, (0.36, 0.30, 0.05)), (1.0, (0.20, 0.12, 0.05))),
    "aspen_twig": ((0.0, (0.430, 0.420, 0.330)), (0.45, (0.300, 0.285, 0.215)), (0.75, (0.150, 0.120, 0.085)), (1.0, (0.140, 0.085, 0.050))),
    "aspen_scar": ((0.0, (0.026, 0.024, 0.022)), (0.5, (0.055, 0.050, 0.045)), (1.0, (0.120, 0.105, 0.088))),
    "cottonwood_leaf": ((0.0, (0.072, 0.106, 0.060)), (0.35, (0.086, 0.125, 0.062)), (0.7, (0.115, 0.155, 0.066)), (0.92, (0.172, 0.200, 0.075)), (0.97, (0.34, 0.29, 0.05)), (1.0, (0.20, 0.13, 0.05))),
    "cottonwood_twig": ((0.0, (0.170, 0.150, 0.122)), (0.4, (0.225, 0.200, 0.158)), (0.8, (0.265, 0.215, 0.135)), (1.0, (0.200, 0.135, 0.062))),
    "dead_twig": ((0.0, (0.420, 0.395, 0.350)), (0.5, (0.290, 0.265, 0.230)), (1.0, (0.130, 0.110, 0.088))),
}
NAMES = list(ROWS); HEIGHT = 64                       # 16 places of 4 rows; the spare ones repeat the last row
assert len(NAMES) * 4 <= HEIGHT


def row_v(name): return (NAMES.index(name) * 4 + 2) / HEIGHT


def table():
    """(HEIGHT, 64, 3) linear colours."""
    x = (np.arange(64) + 0.5) / 64; T = np.zeros((HEIGHT, 64, 3))
    for i, n in enumerate(NAMES):
        k = ROWS[n]; p = [a[0] for a in k]
        for c in range(3): T[i * 4:i * 4 + 4, :, c] = np.interp(x, p, [a[1][c] for a in k])
    T[len(NAMES) * 4:] = T[len(NAMES) * 4 - 1]
    return T


def srgb(a): return np.where(a <= 0.0031308, 12.92 * a, 1.055 * np.maximum(a, 1e-9) ** (1 / 2.4) - 0.055)


def write(folder):
    a = (np.clip(srgb(table()), 0, 1) * 255 + 0.5).astype(np.uint8); h, w, _ = a.shape
    raw = b"".join(b"\0" + a[y].tobytes() for y in range(h)); chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, "woody_palette.png"), "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + chunk(b"sRGB", b"\0") + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))
    with open(os.path.join(folder, "woody_palette.json"), "w", encoding="utf-8") as f:
        json.dump({"picture": "woody_palette.png", "width": w, "height": h, "row_pixels": 4, "u": "variation between individuals and leaves, 0..1 (the last 5 % of a leaf row: yellow and brown leaves; stems: old bark to young shoot)",
                   "rows": {n: {"row": i, "v": row_v(n)} for i, n in enumerate(NAMES)}}, f, indent=1)


if __name__ == "__main__": write(sys.argv[1])
