"""The twilight's photographs for a day that passes (0.101): unreal/Content/TimeOfDay/<name>.sky, which the game reads itself (Source/GrudgeLapUE/GlpSkyMix.cpp).

Usage: python sky_clock.py <folder with sky_<name>.png and .json, from sky_photo.py> <out folder> [name ...]

The level's skies belong to its four hours. Between them, and after the sun has gone, the sky is another one: these four hang there, each when the sun stands as far under or over the horizon as it did
when the photograph was taken (GlpDaylight.cpp, ClearSkies):
  dawn     qwantani_dawn_puresky      the first light, the sun seven degrees under the horizon
  first    qwantani_sunrise_puresky   the sun's upper edge
  sunset   belfast_sunset_puresky     the last of the sun
  evening  qwantani_dusk_2_puresky    five degrees under
All of Poly Haven (CC0), prepared as the level's are: `python sky_photo.py <the 8K .hdr> sky_<name> <folder>`.

They are files beside the packages and not textures of the level, so that the game can have them without its content being cooked anew. A file: the mark "GLSY", width and height, where the sun stands
(the share of the width from the left, degrees up), the light of the picture's unit, of its horizon and of all of it in cd/m2 for one lux on level ground, the light round the horizon (sky_photo.py, round,
as for a clear sky), and the picture in blocks of BC7, made with the engine's own compressor."""
import concurrent.futures
import ctypes
import json
import math
import os
import site
import struct
import sys

sys.path.append(site.getusersitepackages())
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from PIL import Image

import sky_photo

ENGINE = os.environ.get("UE_ROOT", r"C:\UE\5.8")
# How wide each is kept (the wide gradients of a clear twilight need no more than half of the photograph's), and how many degrees round from its sun the range stands (sky_photo.py, range).
SKIES = {"dawn": (4096, 215.0), "first": (4096, 207.0), "sunset": (8192, 45.0), "evening": (4096, 40.0)}


class Surface(ctypes.Structure):
    _fields_ = [("pixels", ctypes.c_void_p), ("width", ctypes.c_int32), ("height", ctypes.c_int32), ("stride", ctypes.c_int32)]


def blocks(picture):
    """The picture in BC7: a byte a texel."""
    library = ctypes.CDLL(os.path.join(ENGINE, r"Engine\Binaries\ThirdParty\Intel\ISPCTexComp\Win64-Release\ispc_texcomp.dll"))
    settings = ctypes.create_string_buffer(256)
    library.GetProfile_slow(settings)
    height, width, _ = picture.shape
    pixels = np.dstack([picture, np.full((height, width, 1), 255, np.uint8)]).copy(order="C")
    made = np.zeros(width * height, np.uint8)
    rows = 32

    def part(top):
        surface = Surface(pixels.ctypes.data + top * width * 4, width, min(rows, height - top), width * 4)
        library.CompressBlocksBC7(ctypes.byref(surface), ctypes.c_void_p(made.ctypes.data + top * width), settings)

    with concurrent.futures.ThreadPoolExecutor(max(os.cpu_count() - 4, 1)) as pool:
        list(pool.map(part, range(0, height, rows)))
    return made.tobytes()


def shrunk(picture, width):
    """Averaged as light, with a grain of one step again: without it the gradients show bands."""
    many = picture.shape[1] // width
    if many <= 1:
        return picture
    q = picture.astype(np.float32) / 255.0
    q = np.where(q <= 0.04045, q / 12.92, ((q + 0.055) / 1.055) ** 2.4)
    q = q.reshape(q.shape[0] // many, many, width, many, 3).mean((1, 3))
    q = np.where(q <= 0.0031308, q * 12.92, 1.055 * np.maximum(q, 1e-9) ** (1 / 2.4) - 0.055)
    return np.clip(q * 255.0 + np.random.default_rng(7).random(q.shape, np.float32), 0, 255).astype(np.uint8)


def make(name, folder, out):
    width, degrees = SKIES[name]
    sky_photo.of_the_range(f"sky_{name}", folder, degrees)
    sky_photo.of_the_round(f"sky_{name}", folder, clear=True)
    told = json.load(open(os.path.join(folder, f"sky_{name}.json")))
    picture = shrunk(np.asarray(Image.open(os.path.join(folder, told["picture"])).convert("RGB")), width)
    height = picture.shape[0]
    light = told["round"]["light"][0]
    lux = 1.0 / math.pi
    data = struct.pack("<Iii2f", 0x59534C47, width, height, told["sun_u"], told["sun_up"])
    data += struct.pack("<9f", lux, lux, lux, *(lux * v for v in told["horizon"]), *(lux * v for v in told["colour"]))
    data += struct.pack("<fi", told["round"]["up"][0], len(light)) + struct.pack(f"<{3 * len(light)}f", *(v for one in light for v in one))
    packed = blocks(picture)
    os.makedirs(out, exist_ok=True)
    path = os.path.join(out, f"{name}.sky")
    with open(path, "wb") as file:
        file.write(data + packed)
    # Read back as any reader of DDS files does, to know what the blocks have kept of it.
    head = b"DDS " + struct.pack("<7I44x", 124, 0x1 | 0x2 | 0x4 | 0x1000 | 0x80000, height, width, len(packed), 0, 0) + struct.pack("<2I4s5I", 32, 0x4, b"DX10", 0, 0, 0, 0, 0) + struct.pack("<5I", 0x1000, 0, 0, 0, 0) + struct.pack("<5I", 98, 3, 0, 1, 0)
    check = os.path.join(folder, f"sky_{name}.dds")
    with open(check, "wb") as file:
        file.write(head + packed)
    again = np.asarray(Image.open(check).convert("RGB"), np.float32)
    off = np.abs(again - picture)
    print(f"{path}: {width} x {height}, {os.path.getsize(path) / 1e6:.1f} MB; the blocks are {off.mean():.2f} of 255 off on the average, {np.percentile(off, 99.9):.0f} at the thousandth")


def main():
    folder, out = sys.argv[1:3]
    for name in sys.argv[3:] or SKIES:
        make(name, folder, out)


if __name__ == "__main__":
    main()
