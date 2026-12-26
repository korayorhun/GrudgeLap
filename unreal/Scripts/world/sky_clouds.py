"""The day's clouds out of a photographed sky: Import/World/Sky/clouds_day.png (rgb: the clouds' own light, a: how much of the blue behind them comes through).

Usage: python sky_clouds.py <the .hdr of a clear or partly cloudy sky, upper half used> <out folder> [preview.jpg] [-name day2] [-star 24] [-sun 0.45,100,60]
-name: another photograph of the clear day: clouds_<name>.png and sky_<name>.json. -star: a cloudless sky in which the lens drew rays round the sun: nothing within so many degrees is a cloud.
-sun: a sky full of cloud and haze round its sun: towards it the photograph is shown whole, at such a share of its light; from so many degrees off the sun on more and more, from the last number on
nothing else.
Also writes dome.glb, the sphere it is painted on (u once round from +x towards +z, v from the zenith to the horizon and no further), and sky.json (where the
photograph's sun stands).

A photograph of the whole sky would bring its own blue, its own haze and its own horizon, and the mountains, drawn through the engine's air, would stand before
them like a cut-out. So only the clouds are taken. Wherever a pixel lies between the clear sky's colour S and a cloud's own white k it is p * k + t * S, two
unknowns (the cloud's light p, the share t of the blue that comes through) and the red and the blue channel to find them from. S is a smooth sky fitted to the
pixels that are surely clear. The picture is laid over the engine's sky the same way: p * white + t * sky.
The sun's disc and its glare go: the engine draws its own.
Two colours tell a cloud from the sky only where the sky is blue. Towards the sun, and low down, the photograph's air is as white as its clouds: a cloud's grey belly was then taken for a hole and the
engine's clean blue shone through it, cyan under a white rim. There the photograph itself is the better sky (-sun).

Coding: p over its scale K as q = p / (p + K), sRGB; t linear. K and the white are the material's (dress.py sky)."""
import json
import os
import site
import sys

sys.path.append(site.getusersitepackages())
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from PIL import Image
from scipy import ndimage

import hdr
from glb import Writer

K = 1.0                                                    # of the file's own units: a sunlit cloud's middle tones


def angles(h, w, sun):
    """Elevation and the angle from the sun, radians, of the pixels of an upper half h x w."""
    el = (0.5 - (np.arange(h) + 0.5) / (2 * h)) * np.pi
    az = (np.arange(w) + 0.5) / w * 2 * np.pi
    sel, saz = sun
    cos = np.sin(el)[:, None] * np.sin(sel) + np.cos(el)[:, None] * np.cos(sel) * np.cos(az[None] - saz)
    return np.broadcast_to(el[:, None], (h, w)), np.arccos(np.clip(cos, -1, 1))


def features(el, gamma):
    deg = np.degrees(np.maximum(el, 0.004))
    air = 1.0 / (np.sin(np.radians(deg)) + 0.50572 * (deg + 6.07995) ** -1.6364)
    air = np.minimum(air, 14.0)
    low = 1.0 - np.exp(-0.32 * air)
    c = np.cos(gamma)
    return np.stack([np.ones_like(air), low, low * low, np.exp(-gamma / 0.10), np.exp(-gamma / 0.30), np.exp(-gamma / 0.9), c * c, c, low * c, low * np.exp(-gamma / 0.5)], -1)


def clear_sky(small, sun):
    """The fitted clear sky's coefficients, from a small copy of the photograph."""
    h, w, _ = small.shape
    el, gamma = angles(h, w, sun)
    f = features(el, gamma)
    ratio = small[..., 0] / np.maximum(small[..., 2], 1e-6)
    use = (el > np.radians(2.5)) & (gamma > np.radians(7.0))
    # Surely clear: the bluest fifth of its height, and smooth.
    limit = np.array([np.percentile(r, 22) for r in ratio])[:, None]
    grey = np.log(np.maximum(small.sum(-1), 1e-6))
    rough = np.abs(grey - ndimage.gaussian_filter(grey, 2.0, mode=("nearest", "wrap")))
    clear = use & (ratio <= limit) & (rough < 0.05)
    logs = np.log(np.maximum(small, 1e-6))
    for turn in range(14):
        a = f[clear]
        weight = np.cos(el[clear])[:, None]
        ridge = np.eye(f.shape[-1]) * 1e-3 * clear.sum() * 0.01
        coefficients = np.linalg.solve((a * weight).T @ a + ridge, (a * weight).T @ logs[clear])
        fit = f @ coefficients
        off = logs - fit
        blue = np.log(ratio) - (fit[..., 0] - fit[..., 2])
        band = 0.10 if turn < 8 else 0.06
        clear = use & (rough < 0.06) & (np.abs(off[..., 0]) < band * 2.0) & (blue < band) & (blue > -2.5 * band)
    print(f"clear sky: {clear.mean() * 100:.0f} % of the half, fitted to {np.abs(off[clear]).mean() * 100:.1f} % of its light")
    return coefficients, clear


def glare_of(small, fitted, el, gamma):
    """How much more light than the fitted clear sky the air round the sun gives, a ring of a degree at a time (n x 3, from 0 degrees): what the darkest seventh of a ring has too much
    is the air's, not a cloud's; taken for a cloud it lay on the engine's blue as white rags."""
    over = np.log(np.maximum(small, 1e-6) / np.maximum(fitted, 1e-6))
    deg = np.degrees(gamma)
    rings = np.zeros((61, 3))
    for ring in range(60, -1, -1):                         # inwards: a ring too small to ask keeps the light of the one outside it
        here = (np.abs(deg - ring) < 1.0) & (el > np.radians(3.0))
        rings[ring] = np.maximum(np.percentile(over[here], 15, axis=0), 0.0) if here.sum() > 40 else rings[min(ring + 1, 60)]
    fade = np.clip((58.0 - np.arange(61)) / 18.0, 0, 1)[:, None]
    return ndimage.gaussian_filter1d(np.minimum.accumulate(rings, 0), 1.5, axis=0, mode="nearest") * fade


def with_glare(sky, gamma, rings):
    at = np.clip(np.degrees(gamma), 0, 59.999)
    i = at.astype(int)
    s = (at - i)[..., None]
    return sky * np.exp(rings[i] * (1 - s) + rings[i + 1] * s)


def split(rgb, sky, white):
    """The cloud's light (in units of its white) and what comes through, by the red and the blue channel; green keeps the cloud's own tint."""
    r, b = rgb[..., 0], rgb[..., 2]
    kr, kb = white[0], white[2]
    det = np.maximum(kr * sky[..., 2] - kb * sky[..., 0], 1e-5)
    p = (r * sky[..., 2] - b * sky[..., 0]) / det
    t = (kr * b - kb * r) / det
    return p, t


def dome(path, radius=90000.0, around=256):
    """A sphere farther out than any mountain; below the horizon it keeps the horizon's row."""
    up = np.radians(np.r_[-90.0, -40.0, -15.0, -5.0, 0.0, 1.0, 2.0, 4.0, 7.0, np.arange(11.0, 90.1, 79.0 / 18.0)])
    turn = np.linspace(0.0, 2.0 * np.pi, around + 1)
    e, a = (v.ravel() for v in np.meshgrid(up, turn, indexing="ij"))
    n = np.stack([np.cos(e) * np.cos(a), np.sin(e), np.cos(e) * np.sin(a)], 1)
    uv = np.stack([a / (2.0 * np.pi), np.clip(1.0 - e / (0.5 * np.pi), 0.0, 1.0)], 1)
    i = (np.arange(len(up) - 1)[:, None] * (around + 1) + np.arange(around)).ravel()
    faces = np.concatenate([np.stack([i, i + 1, i + around + 2], 1), np.stack([i, i + around + 2, i + around + 1], 1)])
    writer = Writer()
    writer.mesh("SkyDome", [dict(position=n * radius, normal=-n, uv0=uv, index=faces, material="W_Sky")])
    writer.save(path)


def main():
    words = sys.argv[1:]
    told = {}
    for key in ("-name", "-star", "-sun"):
        if key in words:
            at = words.index(key)
            told[key] = words[at + 1]
            del words[at:at + 2]
    source, out = words[:2]
    name, star = told.get("-name", "day"), float(told.get("-star", 0.0))
    whole, out_from, in_to = (float(v) for v in told.get("-sun", "0,1,0").split(","))
    os.makedirs(out, exist_ok=True)
    dome(os.path.join(out, "dome.glb"))
    photo = hdr.read(source)
    photo = photo[:photo.shape[0] // 2]
    h, w, _ = photo.shape
    step = w // 1024
    small = photo[:h // step * step].reshape(h // step, step, w // step, step, 3).mean((1, 3))
    light = small @ np.array([0.2126, 0.7152, 0.0722])
    y, x = np.unravel_index(np.argmax(ndimage.gaussian_filter(light, 1.0, mode=("nearest", "wrap"))), light.shape)
    sun = ((0.5 - (y + 0.5) / (2 * small.shape[0])) * np.pi, (x + 0.5) / small.shape[1] * 2 * np.pi)
    print(f"sun: {np.degrees(sun[0]):.1f} degrees up, at {(x + 0.5) / small.shape[1]:.4f} of the width")
    json.dump({"picture": f"clouds_{name}.png", "sun_u": round((x + 0.5) / small.shape[1], 5), "sun_up": round(float(np.degrees(sun[0])), 2), "scale": K}, open(os.path.join(out, "sky.json" if name == "day" else f"sky_{name}.json"), "w"), indent=1)
    coefficients, clear = clear_sky(small, sun)
    el, gamma = angles(*small.shape[:2], sun)
    rings = glare_of(small, np.exp(features(el, gamma) @ coefficients), el, gamma)

    # The clouds' white: the brightest tenth of what is certainly cloud, away from the sun and the horizon.
    ratio = small[..., 0] / small[..., 2]
    cloud = (el > np.radians(8)) & (gamma > np.radians(25)) & (ratio > 0.76)
    if cloud.sum() > 2000:
        bright = cloud & (light > np.percentile(light[cloud], 80))
        white = np.median(small[bright] / light[bright][:, None], 0)
        print("the clouds' white", white.round(3), "their light", np.percentile(light[cloud], (10, 50, 90)).round(3))
    else:
        white = np.array([1.01, 0.995, 0.975])             # a handful of small clouds: a sunlit cloud's white
    # Over the sun itself the photograph is burnt out: thin cloud with the light of the ring round it, for the engine's own disc to shine through.
    p, t = split(small, with_glare(np.exp(features(el, gamma) @ coefficients), gamma, rings), white)
    beside = (gamma > np.radians(4.5)) & (gamma < np.radians(7.5))
    ring_light, ring_through = float(np.median(np.maximum(p[beside], 0))), float(np.median(np.clip(t[beside], 0, 1)))

    result = np.empty((h, w, 4), np.uint8)
    rows = 256
    rng = np.random.default_rng(3)
    for top in range(0, h, rows):
        part = photo[top:top + rows]
        e = (0.5 - (np.arange(top, top + len(part)) + 0.5) / (2 * h)) * np.pi
        # The fit is smooth: read it every sixteenth column.
        az = (np.arange(0, w + 16, 16) + 0.5) / w * 2 * np.pi
        cos = np.sin(e)[:, None] * np.sin(sun[0]) + np.cos(e)[:, None] * np.cos(sun[0]) * np.cos(az[None] - sun[1])
        g = np.arccos(np.clip(cos, -1, 1))
        coarse = np.exp(features(np.broadcast_to(e[:, None], g.shape), g) @ coefficients)
        at = np.arange(w) / 16.0
        i = at.astype(int)
        s = (at - i)[None, :, None]
        sky = coarse[:, i] * (1 - s) + coarse[:, i + 1] * s
        gam = g[:, i] * (1 - s[..., 0]) + g[:, i + 1] * s[..., 0]
        sky = with_glare(sky, gam, rings)
        p, t = split(part, sky, white)
        # A cloud's own light is grey within a few percent; what the two channels leave over in green goes to it.
        green = (part[..., 1] - np.clip(t, 0, 1) * sky[..., 1]) / np.maximum(p * white[1], 1e-4)
        tint = np.stack([np.ones_like(p), np.clip(green, 0.985, 1.04), np.ones_like(p)], -1)
        # The clear sky's own small faults are no cloud, its noise neither. Only the light tells: a cloud's shaded side is as blue as the sky (t near 1).
        # It is asked of a hand's breadth of pixels at once: the grain of the photograph is no cloud either.
        around = ndimage.gaussian_filter(p, w / 8192.0, mode=("nearest", "wrap"))
        solid = np.clip((around / np.maximum(sky[..., 2], 1e-5) - 0.045) / 0.10, 0, 1)
        # Near the sun a cloud's dark middle gives less light than the air's glare beside it; there the colour tells: what lets little of the blue through is a cloud.
        dense = np.clip((0.62 - ndimage.gaussian_filter(np.clip(t, 0, 1), w / 8192.0, mode=("nearest", "wrap"))) / 0.30, 0, 1)
        solid = np.maximum(solid, dense)
        solid = solid * solid * (3 - 2 * solid)
        if star:
            solid = solid * np.clip((np.degrees(gam) - star) / 8.0, 0, 1)
        t = 1.0 - (1.0 - np.clip(t, 0, 1)) * solid
        p = np.maximum(p, 0) * solid
        if whole:
            # No cloud gives more light than its photograph shows. And where the clear air itself is nearly as white as a cloud (pale, 1 the cloud's own colour), the two colours hardly tell them apart
            # any more: there what is visibly greyer than the air is a cloud, and no blue shines through it.
            own = (part / white) @ np.array([0.2126, 0.7152, 0.0722])
            pale = sky[..., 0] / sky[..., 2] * white[2] / white[0]
            over = (part[..., 0] / np.maximum(part[..., 2], 1e-6) * white[2] / white[0] - pale) / np.maximum(1.0 - pale, 0.04)
            grey = np.maximum(np.clip((over - 0.15) / 0.35, 0, 1), np.clip((pale - 0.80) / 0.10, 0, 1)) * np.clip((pale - 0.64) / 0.12, 0, 1)
            grey = grey * grey * (3 - 2 * grey)
            p = np.minimum(p, own)
            p, t = p + (own - p) * grey, t * (1.0 - grey)
        # Round the sun the photograph is glare: its clouds there keep the light of the ones beside them.
        glare = np.clip((np.degrees(gam) - 4.0) / 14.0, 0, 1)
        p = np.minimum(p, 2.2 + 6.0 * glare)
        disc = np.clip((4.5 - np.degrees(gam)) / 2.0, 0, 1) * (0.0 if star else 1.0)
        p, t = p + (min(ring_light, 2.2) - p) * disc, t + (max(ring_through, 0.5) - t) * disc
        # Towards the sun the photograph whole, sky and clouds (-sun). A camera turned to the sun is stopped down, and the picture's exposure here is the land's: so it gets a smaller share of its light the
        # nearer the sun is, or all of it lies in the film curve's shoulder, white on white.
        near = np.clip((out_from - np.degrees(gam)) / (out_from - in_to), 0, 1) if whole else np.zeros_like(gam)
        near = near * near * (3 - 2 * near)
        stop = np.clip((75.0 - np.degrees(gam)) / 45.0, 0, 1)
        stop = 1.0 - (1.0 - whole) * stop * stop * (3 - 2 * stop)
        t = t * (1.0 - near * np.clip((np.degrees(gam) - 1.5) / 1.5, 0, 1))      # the engine's own disc shines through a small hole
        # The last degrees over the horizon are the engine's haze.
        keep = np.clip((np.degrees(e) - 1.2) / 3.2, 0, 1)[:, None]
        p, t = p * keep, 1.0 - (1.0 - t) * keep
        q = np.clip((p / (p + K))[..., None] * tint, 0, 1)
        if whole:
            light = K * q / np.maximum(1.0 - q, 1e-3) * (1.0 - near[..., None]) + np.minimum(part / white, 4.0 + 4.2 * glare[..., None]) * (stop * near * keep)[..., None]
            q = light / (light + K)
        q = np.where(q <= 0.0031308, q * 12.92, 1.055 * q ** (1 / 2.4) - 0.055)
        result[top:top + rows, :, :3] = np.clip(q * 255 + rng.random(q.shape), 0, 255).astype(np.uint8)
        result[top:top + rows, :, 3] = np.clip(t * 255 + rng.random(t.shape), 0, 255).astype(np.uint8)
    Image.fromarray(result).save(os.path.join(out, f"clouds_{name}.png"), compress_level=3)
    if len(words) > 2:
        k = max(1, w // 4096)
        r = result[::k, ::k].astype(np.float32) / 255
        q = np.where(r[..., :3] <= 0.04045, r[..., :3] / 12.92, ((r[..., :3] + 0.055) / 1.055) ** 2.4)
        p = K * q / np.maximum(1 - q, 1e-3)
        el2, _ = angles(*r.shape[:2], sun)
        blue = np.array([0.075, 0.125, 0.27]) + np.array([0.30, 0.33, 0.30]) * np.exp(-np.maximum(el2, 0) / 0.16)[..., None]
        over = p + r[..., 3:] * blue
        original = photo[::k, ::k] / white
        show = lambda v: (np.clip(1 - np.exp(-v * 1.6), 0, 1) ** (1 / 2.2) * 255).astype(np.uint8)
        Image.fromarray(np.concatenate([show(original), show(over), np.repeat((r[..., 3:] * 255).astype(np.uint8), 3, -1)])).save(words[2], quality=88)


if __name__ == "__main__":
    main()
