"""The shoulder's real stones: single pieces of crushed cinder, patches of them to lay on the gravel strip, and a few rocks for the outer verge.
Usage: python road_stones.py [single] [patches] [rocks] [skin]        (without any, all of them)
Writes into Import/World/Road, one mesh a file, metres, y up, the origin on the ground at the middle:
  stone_<a-f>_<s|m|l>.glb     six shapes of 12, 26 and 45 mm
  gravel_<1-5>.glb            1 x 1 m, 200 to 600 stones of 4 to 40 mm, thinning out towards the rim, up to 60 000 triangles
  rock_<1-6>.glb              rocks of 10 to 35 cm at scale 1: three of dark scoria, three grey-brown field stones (scans of Poly Haven, made small)
  T_Road_Rock_Color.png, T_Road_Rock_Normal.png    their skin, 0.25 x 0.25 m: sRGB, a neutral albedo of 0.40; OpenGL normals
Material W_Road_Stone: base colour = skin colour x COLOR_0; UV0 in metres / 0.25. The patches' stones sit 5 to 40 % deep in the ground.
The engine raises a mesh's colours to the power of 2.2 (build_scene.linear_vertex_colour), though the importer hands them over as they stand in the file. The stones' and patches' are
written with the root of that, so that a tone here is the albedo in the picture; without it a foot darkened to 0.42 arrives as 0.15, and against the light every stone is a black crumb.
The rocks were matched by eye through that power and keep it."""
import json
import os
import struct
import sys

from scipy.spatial import ConvexHull

import glb
from road_lib import *

SKIN, SKIN_TONE = 0.25, 0.40        # the skin's tile in metres and its mean albedo, by which the vertex colours are divided
# Tones of single stones, linear albedo: the paint from rust over burnt orange to brown, worn ochre, one in thirty near black, and those that have lost it: grey-brown rock, some of it pale
# (road_shaders.py Weathered has the same tones for the stones of the strip).
TONES = [(0.27, np.array((0.168, 0.053, 0.013))), (0.26, np.array((0.142, 0.050, 0.014))), (0.19, np.array((0.100, 0.046, 0.018))), (0.11, np.array((0.160, 0.076, 0.026))),
         (0.04, np.array((0.045, 0.034, 0.028))), (0.10, np.array((0.112, 0.092, 0.067))), (0.03, np.array((0.175, 0.148, 0.110)))]


# ---- shapes ----------------------------------------------------------------------------------------------

def sphere(level):
    """An icosphere: unit directions and triangles."""
    p = (1 + math.sqrt(5)) / 2
    v = np.array([(-1, p, 0), (1, p, 0), (-1, -p, 0), (1, -p, 0), (0, -1, p), (0, 1, p), (0, -1, -p), (0, 1, -p), (p, 0, -1), (p, 0, 1), (-p, 0, -1), (-p, 0, 1)], np.float64)
    t = np.array([(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4), (11, 10, 2), (10, 7, 6), (7, 1, 8), (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9), (4, 9, 5),
                  (2, 4, 11), (6, 2, 10), (8, 6, 7), (9, 8, 1)])
    v /= np.linalg.norm(v, axis=1, keepdims=True)
    for _ in range(level):
        e = np.sort(np.concatenate([t[:, (0, 1)], t[:, (1, 2)], t[:, (2, 0)]]), 1)
        u, back = np.unique(e, axis=0, return_inverse=True)
        back = back.reshape(-1)
        mid = v[u[:, 0]] + v[u[:, 1]]
        mid /= np.linalg.norm(mid, axis=1, keepdims=True)
        n, m = len(v), len(t)
        a, b, c = back[:m] + n, back[m:2 * m] + n, back[2 * m:] + n
        t = np.concatenate([np.stack([t[:, 0], a, c], 1), np.stack([t[:, 1], b, a], 1), np.stack([t[:, 2], c, b], 1), np.stack([a, b, c], 1)])
        v = np.concatenate([v, mid])
    return v, t


class Lumps:
    """Smooth noise in space, deviation about 1."""
    def __init__(self, rng):
        self.table = rng.standard_normal((32, 32, 32)).astype(np.float32)

    def __call__(self, p):
        i = np.floor(p).astype(int)
        f = p - i
        f = f * f * (3 - 2 * f)
        out = 0.0
        for dx in (0, 1):
            for dy in (0, 1):
                for dz in (0, 1):
                    w = (f[:, 0] if dx else 1 - f[:, 0]) * (f[:, 1] if dy else 1 - f[:, 1]) * (f[:, 2] if dz else 1 - f[:, 2])
                    out = out + w * self.table[(i[:, 0] + dx) % 32, (i[:, 1] + dy) % 32, (i[:, 2] + dz) % 32]
        return out * 1.6

    def rough(self, p, octaves=4, gain=0.55):
        total, a, power = 0.0, 1.0, 0.0
        for o in range(octaves):
            total = total + a * self(p * 2.0 ** o + 7.3 * o)
            power += a * a
            a *= gain
        return total / math.sqrt(power)


def broken(rng, level, planes=13, sharp=16.0, lumps=0.05, pits=0.0):
    """A stone as a crusher leaves it: flat faces knocked off a lump, their edges a little worn, the skin rough and, for lava, pitted. About 1 across its longest axis."""
    d, t = sphere(level)
    k = np.arange(planes) + 0.5
    lat, lon = np.arccos(1 - 2 * k / planes), math.pi * (1 + math.sqrt(5)) * k
    n = np.stack([np.cos(lon) * np.sin(lat), np.sin(lon) * np.sin(lat), np.cos(lat)], 1) + rng.normal(0, 0.34, (planes, 3))
    n /= np.linalg.norm(n, axis=1, keepdims=True)
    away = rng.uniform(0.62, 1.0, planes)
    facing = np.maximum(d @ n.T, 0) / away
    r = np.power(np.power(facing, sharp).sum(1), -1 / sharp)
    noise = Lumps(rng)
    r *= 1 + lumps * noise.rough(d * 2.1 + rng.uniform(0, 20, 3), 4)
    if pits:
        hole = noise(d * 9.0 + rng.uniform(0, 20, 3)) * 0.6 + noise(d * 17.0 + rng.uniform(0, 20, 3)) * 0.5
        r *= 1 - pits * np.clip(hole - 0.55, 0, 1.2)
    p = d * np.minimum(r, 1.5)[:, None] * np.array((1.0, rng.uniform(0.66, 0.92), rng.uniform(0.46, 0.74)))
    p -= (p.max(0) + p.min(0)) / 2
    return p / (p.max(0) - p.min(0)).max(), t


def chip(rng, points=13):
    """A small one: the hull of a few points, some thirty flat faces."""
    p = rng.normal(0, 1, (points, 3))
    p /= np.linalg.norm(p, axis=1, keepdims=True)
    p *= rng.uniform(0.8, 1.0, (points, 1)) * np.array((1.0, rng.uniform(0.6, 0.95), rng.uniform(0.42, 0.75)))
    hull = ConvexHull(p)
    t = hull.simplices.copy()
    out = np.einsum("ij,ij->i", np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]]), hull.equations[:, :3]) < 0
    t[out] = t[out][:, ::-1]
    p -= (p.max(0) + p.min(0)) / 2
    return p / (p.max(0) - p.min(0)).max(), t


def creased(p, t, angle=32.0):
    """Vertices split where two faces meet at more than angle degrees; returns positions, normals, triangles."""
    e1, e2 = p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]]
    f = np.cross(e1, e2)
    area = np.linalg.norm(f, axis=1, keepdims=True)
    f = f / np.maximum(area, 1e-15)
    smooth = np.zeros_like(p)
    for k in range(3):
        np.add.at(smooth, t[:, k], f * area)
    smooth /= np.maximum(np.linalg.norm(smooth, axis=1, keepdims=True), 1e-15)
    corner = t.reshape(-1)
    own = np.repeat(f, 3, 0)
    blend = smooth[corner]
    hard = (own * blend).sum(1) < math.cos(math.radians(angle))
    n = np.where(hard[:, None], own, blend)
    key = np.concatenate([corner[:, None], np.rint(n * 60).astype(np.int64)], 1)
    _, first, back = np.unique(key, axis=0, return_index=True, return_inverse=True)
    return p[corner[first]], n[first], back.reshape(-1, 3)


def box_uv(p, n):
    """Metres / SKIN on the plane a vertex faces most."""
    k = np.argmax(np.abs(n), 1)
    u = np.where(k == 0, p[:, 2], p[:, 0])
    v = np.where(k == 1, p[:, 2], p[:, 1])
    return np.stack([u, v], 1) / SKIN


def turned(rng, lie=0.35):
    """A random turn that lets most stones lie on a broad side: about the vertical at will, tipped by lie radians or so. Up is z here."""
    a, b, c = rng.uniform(0, 2 * math.pi), rng.normal(0, lie), rng.normal(0, lie)
    ca, sa, cb, sb, cc, sc = math.cos(a), math.sin(a), math.cos(b), math.sin(b), math.cos(c), math.sin(c)
    return np.array(((ca, -sa, 0), (sa, ca, 0), (0, 0, 1))) @ np.array(((cb, 0, sb), (0, 1, 0), (-sb, 0, cb))) @ np.array(((1, 0, 0), (0, cc, -sc), (0, sc, cc)))


def tone(rng):
    k = rng.choice(len(TONES), p=np.array([w for w, _ in TONES]) / sum(w for w, _ in TONES))
    return TONES[k][1] * math.exp(rng.normal(0, 0.20)) * np.exp(rng.normal(0, 0.05, 3))


def paint(rng, p, n, colour, ground, height, dusty=0.35, dust=(0.195, 0.128, 0.066), foot=0.72, rise=0.40):
    """Albedo at the vertices: the stone's own, dust on its top, darker (foot) towards the ground it is stuck in, mottled."""
    up = np.clip(n[:, 2], 0, 1)
    share = np.clip((p[:, 2] - ground) / max(height, 1e-5), 0, 1)
    noise = Lumps(rng)
    mottle = np.exp(0.16 * noise.rough(p / max(height, 1e-4) * 1.4 + rng.uniform(0, 30, 3), 3))
    c = colour[None, :] * mottle[:, None]
    grey = c.mean(1, keepdims=True)
    lies = (dusty * up ** 2 * np.clip(0.75 + 0.35 * noise(p / max(height, 1e-4) * 3.0), 0, 1))[:, None]
    return (c * (1 - lies) + np.array(dust) * (0.8 + 1.2 * grey) * lies) * (foot + (1 - foot) * smoothstep(0.0, rise, share))[:, None]


def gltf(p):
    """Blender-like axes (z up) to glTF's (y up), a turn, no mirror."""
    return np.stack([p[:, 0], p[:, 2], -p[:, 1]], 1)


def write(name, parts, note="", power=2.2):
    w = glb.Writer()
    joined, base = {k: [] for k in ("position", "normal", "uv0", "colour", "index")}, 0
    for p, n, uv, c, t in parts:
        joined["position"].append(gltf(p)); joined["normal"].append(gltf(n)); joined["uv0"].append(uv)
        joined["colour"].append(np.concatenate([np.clip(c / SKIN_TONE, 0, 1) ** (1 / power), np.ones((len(c), 1))], 1)); joined["index"].append(t + base)
        base += len(p)
    part = {k: np.concatenate(v) for k, v in joined.items()}
    w.mesh(name, [{**part, "material": "W_Road_Stone"}])
    path = os.path.join(OUT, f"{name}.glb")
    w.save(path)
    size = part["position"].max(0) - part["position"].min(0)
    print(f"  {name}.glb  {len(part['index'])} triangles, {len(part['position'])} vertices, {np.round(size[[0, 2, 1]] * 1000).astype(int)} mm, {os.path.getsize(path) / 1e6:.2f} MB {note}")


# ---- what is made ----------------------------------------------------------------------------------------

def single():
    tones = [TONES[k][1] for k in (0, 1, 2, 3, 5, 1)]                                       # one of the six has lost its paint
    for i, letter in enumerate("abcdef"):
        for size, metres, level in (("s", 0.012, 2), ("m", 0.026, 3), ("l", 0.045, 3)):
            rng = np.random.default_rng(700 + i)
            p, t = broken(rng, level, planes=int(rng.integers(9, 16)), lumps=rng.uniform(0.03, 0.07), pits=0.10 if level > 2 else 0.0)
            p = p @ turned(rng, 0.25).T * metres
            height = p[:, 2].max() - p[:, 2].min()
            p[:, 2] -= p[:, 2].min() + 0.22 * height                                     # a fifth of it in the ground
            p, n, t = creased(p, t)
            write(f"stone_{letter}_{size}", [(p, n, box_uv(p, n), paint(rng, p, n, tones[i], 0.0, 0.78 * height), t)])


def patches():
    for k, count in enumerate((260, 340, 420, 500, 590)):
        rng = np.random.default_rng(800 + k)
        # sizes: many small, few big (metres)
        size = np.sort(np.clip(0.0052 * (1 - rng.random(count)) ** (-1 / 1.75), 0.0052, 0.042))[::-1]
        placed, parts, triangles = np.empty((0, 3)), [], 0
        drift = Lumps(rng)
        for s in size:
            for _ in range(60):
                x, y = rng.uniform(-0.5, 0.5, 2)
                edge = 1.0 - smoothstep(0.30, 0.50, math.hypot(x, y) + 0.05 * float(drift(np.array([[x * 7, y * 7, 0.3]]))[0]))
                lot = smoothstep(-1.4, 0.8, float(drift(np.array([[x * 5 + 9, y * 5, 5.1]]))[0]))
                if rng.random() > edge * (0.25 + 0.75 * lot):
                    continue
                if len(placed) and np.any(np.hypot(placed[:, 0] - x, placed[:, 1] - y) < (placed[:, 2] + s) * 0.40):
                    continue
                break
            else:
                continue
            placed = np.vstack([placed, (x, y, s)])
            if s > 0.024:
                p, t = broken(rng, 3 if s > 0.034 else 2, planes=int(rng.integers(9, 16)), lumps=rng.uniform(0.03, 0.07), pits=0.10 if s > 0.034 else 0.0)
            elif s > 0.013:
                p, t = broken(rng, 1 if s < 0.018 else 2, planes=int(rng.integers(8, 14)), sharp=22.0, lumps=0.05)
            else:
                p, t = chip(rng, int(rng.integers(9, 14)))
            p = p @ turned(rng).T * s
            height = p[:, 2].max() - p[:, 2].min()
            p[:, 2] -= p[:, 2].min() + rng.uniform(0.05, 0.40) * height
            top = p[:, 2].max()
            p[:, :2] += (x, y)
            p, n, t = creased(p, t, 28.0)
            parts.append((p, n, box_uv(p, n), paint(rng, p, n, tone(rng), 0.0, top), t))
            triangles += len(t)
        write(f"gravel_{k + 1}", parts, f"{len(parts)} stones")


def scan_mesh(name):
    """A Poly Haven model as one mesh per node, its colours read from its texture at the vertices (linear)."""
    folder = os.path.join(os.path.dirname(POLYHAVEN), "models", name)
    doc = json.load(open(os.path.join(folder, next(f for f in os.listdir(folder) if f.endswith(".gltf"))), encoding="utf-8"))
    blob = open(os.path.join(folder, doc["buffers"][0]["uri"]), "rb").read()
    kinds, counts = {5121: np.uint8, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}, {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}

    def read(i):
        a = doc["accessors"][i]
        v = doc["bufferViews"][a["bufferView"]]
        t, n = np.dtype(kinds[a["componentType"]]), counts[a["type"]]
        start = v.get("byteOffset", 0) + a.get("byteOffset", 0)
        return np.frombuffer(blob, t, a["count"] * n, start).reshape(-1, n)

    for node in doc["nodes"]:
        if "mesh" not in node:
            continue
        for pr in doc["meshes"][node["mesh"]]["primitives"]:
            a = pr["attributes"]
            p, uv = read(a["POSITION"]).astype(np.float64) * np.array(node.get("scale", (1, 1, 1))), read(a["TEXCOORD_0"]).astype(np.float64)
            material = doc["materials"][pr["material"]]["pbrMetallicRoughness"]
            image = doc["images"][doc["textures"][material["baseColorTexture"]["index"]]["source"]]["uri"]
            rgb = to_linear(read_rgb(os.path.join(folder, image)))
            h, w = rgb.shape[:2]
            x, y = np.floor((uv[:, 0] % 1) * w).astype(int).clip(0, w - 1), np.floor((uv[:, 1] % 1) * h).astype(int).clip(0, h - 1)
            soft = blur(rgb[..., 0], 2), blur(rgb[..., 1], 2), blur(rgb[..., 2], 2)
            colour = np.stack([c[y, x] for c in soft], 1)
            yield node.get("name", name), np.stack([p[:, 0], -p[:, 2], p[:, 1]], 1), read(pr["indices"]).reshape(-1, 3).astype(np.int64), colour


def weld(p, t, colour):
    """Vertices at one place made one, so that normals run over the texture's seams."""
    _, first, back = np.unique(np.rint(p / max(np.ptp(p), 1e-9) * 1e5).astype(np.int64), axis=0, return_index=True, return_inverse=True)
    return p[first], back.reshape(-1)[t], colour[first]


def rocks():
    rng = np.random.default_rng(900)
    made = 0
    for k, (metres, planes) in enumerate(((0.12, 14), (0.20, 17), (0.30, 20))):                  # scoria, knocked out of the same pit
        p, t = broken(rng, 5, planes=planes, sharp=11.0, lumps=0.085, pits=0.055)
        p = p @ turned(rng, 0.15).T * metres
        height = p[:, 2].max() - p[:, 2].min()
        p[:, 2] -= p[:, 2].min() + 0.24 * height
        p, n, t = creased(p, t, 40.0)
        made += 1
        write(f"rock_{made}", [(p, n, box_uv(p, n), paint(rng, p, n, (np.array((0.105, 0.046, 0.028)), np.array((0.060, 0.036, 0.029)), np.array((0.125, 0.052, 0.027)))[k], 0.0, 0.76 * height, 0.45, (0.235, 0.135, 0.078), 0.42, 0.55), t)], power=1.0)
    for name, metres, tint in (("rock_07", 0.16, (1.0, 0.94, 0.86)), ("rock_09", 0.24, (1.0, 0.93, 0.84)), ("boulder_01", 0.34, (1.0, 0.95, 0.88))):
        node, p, t, colour = max(scan_mesh(name), key=lambda m: len(m[1]))
        p, t, colour = weld(p, t, colour)
        p = (p - (p.max(0) + p.min(0)) / 2) / (p.max(0) - p.min(0)).max() * metres
        height = p[:, 2].max() - p[:, 2].min()
        p[:, 2] -= p[:, 2].min() + 0.22 * height
        colour = colour * np.array(tint) * (0.150 / max(luminance(colour).mean(), 1e-3)) ** 0.8
        share = np.clip(p[:, 2] / (0.78 * height), 0, 1)
        colour = colour * (0.45 + 0.55 * smoothstep(0.0, 0.4, share))[:, None]
        q, n, t2 = creased(p, t, 70.0)
        # the split vertices' colours: by place
        from scipy.spatial import cKDTree
        colour = colour[cKDTree(p).query(q)[1]]
        made += 1
        write(f"rock_{made}", [(q, n, box_uv(q, n), colour, t2)], f"from {name}/{node}", 1.0)


def skin():
    """The stones' skin: grains and pores, so fine that only its shimmer is seen."""
    rng = np.random.default_rng(950)
    n = 1024
    wrap = (True, True)
    grain = fbm(rng, (n, n), 40, 5, 0.75, wrap)
    pores = np.clip(noise(rng, (n, n), 9, wrap) - 0.9, 0, 2) + 0.7 * np.clip(noise(rng, (n, n), 18, wrap) - 1.1, 0, 2)
    height = 0.16 * grain - 0.55 * pores                                                 # millimetres
    step = SKIN / n * 1000
    sx, sy = (np.roll(height, -1, 1) - np.roll(height, 1, 1)) / (2 * step), (np.roll(height, -1, 0) - np.roll(height, 1, 0)) / (2 * step)
    z = 1 / np.sqrt(1 + sx * sx + sy * sy)
    normal = np.dstack([-sx * z, sy * z, z])
    save(os.path.join(OUT, "T_Road_Rock_Normal.png"), np.rint(np.clip(normal * 0.5 + 0.5, 0, 1) * 255).astype(np.uint8))
    tone_ = np.exp(0.16 * grain) * (1 - 0.38 * np.clip(pores, 0, 1))
    tone_ /= tone_.mean()
    save(os.path.join(OUT, "T_Road_Rock_Color.png"), to_srgb8(np.repeat(tone_[..., None], 3, 2) * SKIN_TONE, rng))


if __name__ == "__main__":
    makers = {"single": single, "patches": patches, "rocks": rocks, "skin": skin}
    for name in sys.argv[1:] or makers:
        makers[name]()
