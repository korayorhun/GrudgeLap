"""The herd's coats: Import/World/Rural/textures/cow_<coat>_BC.jpg, painted on the cow of rural_cow.py, which calls this; alone: python rural_coats.py <Import/World/Rural>.

The model comes with one painting: red with a white belt behind the shoulder, a white saddle on the rump, a white face with red round the eyes. A herd in that valley is Herefords, Angus and what
the two make together, hardly two marked alike, so the others are painted here: where a texel lies on the cow says whether it is hide or white hair, the painting itself gives the hair's
own light and dark. numpy only: Blender's Python has no more.
"""
import json
import os
import struct
import sys

import numpy as np

SIDE = 1024
# Hide: a tint of the painting's own red (None) or a colour (sRGB, 0..1). white: how far each marking goes, 0 none, 1 as a Hereford's: face, crest (along the neck's top), brisket and belly,
# legs, the tail's switch. eyes: hide round the eyes in a white face. A number of seeds, so that no edge runs like another's.
COATS = {
    "hereford": dict(tint=(0.95, 0.90, 0.88), face=1.0, crest=1.0, belly=1.0, legs=1.0, switch=1.0, eyes=0.0, seed=3),
    "cherry": dict(tint=(0.70, 0.60, 0.58), face=0.86, crest=0.0, belly=0.75, legs=0.55, switch=1.0, eyes=1.0, seed=11),
    "angus": dict(hide=(0.175, 0.155, 0.146), seed=5),
    "baldy": dict(hide=(0.185, 0.160, 0.148), face=1.0, belly=0.55, legs=0.0, switch=0.0, eyes=0.0, seed=17),
    "brockle": dict(hide=(0.200, 0.166, 0.148), face=0.92, belly=0.9, legs=0.45, switch=1.0, eyes=1.0, seed=29),
    "auburn": dict(tint=(0.84, 0.72, 0.66), seed=7),
    "buff": dict(hide=(0.700, 0.585, 0.455), face=0.35, seed=23),
}


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def blur(a, sigma):
    """A Gaussian over a picture (any number of channels), by its transform."""
    h, w = a.shape[:2]
    fy, fx = np.fft.fftfreq(h)[:, None], np.fft.rfftfreq(w)[None]
    k = np.exp(-2.0 * (np.pi * sigma) ** 2 * (fx * fx + fy * fy))
    k = k if a.ndim == 2 else k[..., None]
    return np.fft.irfft2(np.fft.rfft2(a, axes=(0, 1)) * k, s=(h, w), axes=(0, 1))


def spread(a, where, sigma):
    """The picture's mean about every texel, taken only where `where` says: it reaches over what lies between."""
    w = where.astype(np.float64)
    total, sure = np.zeros(a.shape), np.zeros(a.shape[:2])
    # From the fine to the broad: what the narrow mean does not reach, the next one does.
    for s, share in ((sigma, 1.0), (sigma * 4, 1e-3), (sigma * 16, 1e-6)):
        total += share * blur(a * (w[..., None] if a.ndim == 3 else w), s)
        sure += share * blur(w, s)
    return total / np.maximum(sure, 1e-12)[..., None] if a.ndim == 3 else total / np.maximum(sure, 1e-12)


def noise(p, scale, seed):
    """Smooth noise in space, about -1..1."""
    q = p * scale + seed * 7.31
    i = np.floor(q).astype(np.int64)
    f = q - i
    f = f * f * (3 - 2 * f)
    total = 0.0
    for dx in (0, 1):
        for dy in (0, 1):
            for dz in (0, 1):
                h = (i[..., 0] + dx) * 374761393 + (i[..., 1] + dy) * 668265263 + (i[..., 2] + dz) * 2147483647 + seed * 1274126177
                h = (h ^ (h >> 13)) * 1274126177 & 0xffffffff
                w = (f[..., 0] if dx else 1 - f[..., 0]) * (f[..., 1] if dy else 1 - f[..., 1]) * (f[..., 2] if dz else 1 - f[..., 2])
                total = total + w * (((h ^ (h >> 16)) & 0xffff) / 32767.5 - 1.0)
    return total


def atlas(points, normals, uv, triangles):
    """Where every texel lies on the cow with her head up: place and direction, and which texels the cow uses."""
    steps = 10
    a, b = np.meshgrid((np.arange(steps) + 0.5) / steps, (np.arange(steps) + 0.5) / steps)
    inside = a + b < 1
    place, way, used = np.zeros((SIDE, SIDE, 3)), np.zeros((SIDE, SIDE, 3)), np.zeros((SIDE, SIDE), bool)
    for u, v in zip(a[inside], b[inside]):
        w = np.array([1 - u - v, u, v])[None, :, None]
        st = np.clip(((uv[triangles] * w).sum(1) * SIDE).astype(int), 0, SIDE - 1)
        place[st[:, 1], st[:, 0]] = (points[triangles] * w).sum(1)
        way[st[:, 1], st[:, 0]] = (normals[triangles] * w).sum(1)
        used[st[:, 1], st[:, 0]] = True
    place, way = spread(place, used, 0.7) * ~used[..., None] + place * used[..., None], spread(way, used, 0.7) * ~used[..., None] + way * used[..., None]
    return place, way / np.maximum(np.linalg.norm(way, axis=-1, keepdims=True), 1e-9), used


def paint(base, place, way, used):
    """All coats: base is the model's own painting (sRGB 0..1, SIDE x SIDE x 3); returns {name: picture}."""
    lum = base @ np.array([0.3, 0.6, 0.1])
    red = np.clip((base[..., 0] - base[..., 2]) * 3.2 - 0.25, 0, 1) * np.clip(1.6 - 1.9 * lum, 0, 1)
    hide, hair = used & (red > 0.6), used & (red < 0.15) & (lum > 0.45)
    # The hair's own light and dark, against its surroundings of the same colour. Burned-out white has none, and along a marking's edge it is the edge: there it is borrowed from the flank.
    deep = lambda where: blur(where.astype(float), 3.0) > 0.93
    grain = np.where(hide, lum / np.maximum(spread(lum, hide, 6.0), 0.02), np.where(hair, lum / np.maximum(spread(lum, hair, 6.0), 0.02), 1.0))
    sample = grain[520:640, 640:900]
    tile = np.concatenate([np.concatenate([sample, sample[:, ::-1]], 1), np.concatenate([sample[::-1], sample[::-1, ::-1]], 1)], 0)
    tile = np.tile(tile, (SIDE // tile.shape[0] + 1, SIDE // tile.shape[1] + 1))[:SIDE, :SIDE]
    grain = np.clip(np.where(deep(hide) | (deep(hair) & (lum < 0.93)), grain, tile), 0.7, 1.35)
    # The red's own change over the body as a plain law of the place: copied from texel to texel it would show every seam of the picture, and a law of higher order is anybody's guess on the
    # legs, which the painting has in white.
    x, y, z = place[..., 0], place[..., 1], np.abs(place[..., 2])
    law = np.stack([np.ones_like(x), x, y, way[..., 1]], -1)
    known = hide & (x < 0.9)
    red_hide = np.clip(law @ np.linalg.lstsq(law[known], base[known], rcond=None)[0], *np.percentile(base[known], (20, 80), axis=0))
    white_hair = np.array([0.800, 0.775, 0.730]) * (1 - 0.16 * smooth(0.75, 0.15, y) - 0.10 * smooth(0.0, -0.7, way[..., 1]))[..., None]
    row, column = np.mgrid[0:SIDE, 0:SIDE]
    head = used & (column < 0.34 * SIDE) & (row < 0.42 * SIDE)
    eye = np.zeros((SIDE, SIDE))
    for r, c in ((0.151, 0.150), (0.283, 0.150)):
        eye = np.maximum(eye, 1 - smooth(7, 14, np.hypot(row - r * SIDE, column - c * SIDE)))
    made = {}
    for name, how in COATS.items():
        seed = how["seed"]
        rough = 0.6 * noise(place, 7.0, seed) + 0.4 * noise(place, 21.0, seed + 1) + 0.25 * noise(place, 60.0, seed + 2)
        own = np.asarray(how["hide"]) * (red_hide @ np.array([0.3, 0.6, 0.1]) / 0.36)[..., None] ** 0.6 if "hide" in how else red_hide * np.asarray(how["tint"])
        white = np.zeros((SIDE, SIDE))
        if how.get("face"):
            # From the muzzle back to the poll, the less the further; the ears are the neck's colour.
            white = np.where(head, smooth(-0.05, 0.05, x - (1.22 - 0.27 * how["face"]) + 0.05 * rough), 0.0) * min(1.0, how["face"] * 1.4)
            white *= 1 - how.get("eyes", 0) * smooth(0.35, 0.75, red * head + 0.15 * rough * (red > 0.2))
        if how.get("crest"):
            white = np.maximum(white, smooth(0.0, 0.025, 0.045 * how["crest"] - z + 0.02 * rough) * smooth(0.25, 0.5, way[..., 1]) * smooth(0.30, 0.45, x + 0.08 * rough))
        if how.get("belly"):
            under = smooth(-0.15, 0.15, -way[..., 1] - 1.15 + 0.75 * how["belly"] + 0.30 * rough) * smooth(0.40, 0.52, y)
            brisket = smooth(0.0, 0.04, 0.10 * how["belly"] - z + 0.04 * rough) * smooth(0.35, 0.5, x) * smooth(0.25, -0.05, way[..., 1])
            white = np.maximum(white, np.maximum(under, brisket) * ~head)
        if how.get("legs"):
            white = np.maximum(white, smooth(-0.03, 0.03, 0.46 * how["legs"] - y + 0.07 * rough) * (x > -1.15))
        if how.get("switch"):
            white = np.maximum(white, (x < -1.10) * smooth(0.80, 0.62, y + 0.05 * rough))
        picture = (own * (1 - white[..., None]) + white_hair * white[..., None]) * grain[..., None]
        # Eyes, nostrils and udder stay the painter's, the bare skin of a dark cow dark.
        nose = head & (column > 0.262 * SIDE) & (abs(row - 0.217 * SIDE) < 0.055 * SIDE)
        skin = blur(nose.astype(float), 4.0)[..., None]
        tone = 0.32 if "hide" in how and max(how["hide"]) < 0.3 and how.get("face", 0) < 0.5 else 0.8
        picture = picture * (1 - skin) + base * tone * skin
        picture = picture * (1 - eye[..., None]) + np.minimum(base, 0.35) * 0.8 * eye[..., None]
        # Beside the cow's own texels her edge goes on, or a smaller picture of the cow would show the old painting's white at every seam.
        made[name] = np.clip(np.where(used[..., None], picture, spread(picture, used, 1.5)), 0, 1)
    return made


def finished(rural):
    """The atlas read back from the finished red cow."""
    raw = open(os.path.join(rural, "cow", "cow_red.glb"), "rb").read()
    size = struct.unpack_from("<I", raw, 12)[0]
    doc = json.loads(raw[20:20 + size])

    def get(k):
        a = doc["accessors"][k]
        v = doc["bufferViews"][a["bufferView"]]
        parts = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[a["type"]]
        return np.frombuffer(raw, {5126: np.float32, 5125: np.uint32, 5121: np.uint8}[a["componentType"]], a["count"] * parts, 28 + size + v["byteOffset"]).reshape(-1, parts)
    p = doc["meshes"][0]["primitives"][0]
    at = {k: get(v) for k, v in p["attributes"].items()}
    one, two, three = at["TEXCOORD_1"], at["TEXCOORD_2"], at["TEXCOORD_3"]
    return atlas(at["POSITION"] + np.stack([one[:, 0], one[:, 1], two[:, 0]], 1), np.stack([two[:, 1], three[:, 0], three[:, 1]], 1), at["TEXCOORD_0"], get(p["indices"]).reshape(-1, 3))


if __name__ == "__main__":
    from PIL import Image
    textures = os.path.join(sys.argv[1], "textures")
    painting = np.asarray(Image.open(os.path.join(textures, "cow_red_BC.jpg")).convert("RGB")).astype(np.float64) / 255
    for coat, colours in paint(painting, *finished(sys.argv[1])).items():
        Image.fromarray((colours * 255 + 0.5).astype(np.uint8)).save(os.path.join(textures, f"cow_{coat}_BC.jpg"), quality=93)
        print("[cow]", coat)
