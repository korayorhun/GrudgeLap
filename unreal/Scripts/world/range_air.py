"""Clear mountain air at its true density for the far land's proofs: single scattering by molecules and a little aerosol, the sky from the same air, a film-like curve.

air(radiance, distance, directions, eye_height) puts the air before a picture; sky where the distance is infinite. All numbers per metre at the valley's height
(2020 m above the sea). Used by range_quick.py (the look-development renderer) and range_proof.py (Blender's pictures).
"""
import math
import site
import sys

sys.path.append(site.getusersitepackages())
import numba as nb
import numpy as np

RAYLEIGH = np.array([5.8e-6, 13.5e-6, 33.1e-6])          # sea-level air's; the task's figures for the valley
RAYLEIGH_SCALE = 8000.0
AEROSOL = np.array([5.0e-6, 6.0e-6, 7.5e-6])             # a clear summer morning: some 150 km of sight with the molecules
AEROSOL_SCALE = 1500.0
SUN_LIGHT = np.array([1.0, 0.956, 0.89]) * 3.6           # the look-development scene's sun, on a face turned to it
SKY_LIGHT = np.array([0.30, 0.45, 0.72])                 # the whole sky's light on level ground, same units
SUN = np.array([-0.431, 0.682, -0.591]) / math.sqrt(0.431 ** 2 + 0.682 ** 2 + 0.591 ** 2)


@nb.njit(parallel=True, fastmath=True)
def light_of_the_air(d, distance, height, steps, sun_dir, sun_light, sky_light, ray, mie, through, added):
    """What the air lets through and what it adds, per ray and colour. d: unit vectors (y up); distance in metres; exact for an exponential atmosphere
    within each step, the Earth's roundness left out."""
    up = 1.0 / sun_dir[1]
    g = 0.72
    for i in nb.prange(d.shape[0]):
        for j in range(d.shape[1]):
            mu = d[i, j, 0] * sun_dir[0] + d[i, j, 1] * sun_dir[1] + d[i, j, 2] * sun_dir[2]
            pr = 3.0 / (16.0 * math.pi) * (1.0 + mu * mu)
            pm = (1 - g * g) / (4.0 * math.pi * (1 + g * g - 2 * g * mu) ** 1.5)
            rise, length = d[i, j, 1], distance[i, j]
            for k in range(3):
                through[i, j, k], added[i, j, k] = 1.0, 0.0
            for s in range(steps):
                t0, t1 = (s / steps) ** 2 * length, ((s + 1) / steps) ** 2 * length
                y0, y1 = max(height + rise * t0, 0.0), max(height + rise * t1, 0.0)
                middle = 0.5 * (y0 + y1)
                a = (t1 - t0) * (math.exp(-y0 / RAYLEIGH_SCALE) + 4 * math.exp(-middle / RAYLEIGH_SCALE) + math.exp(-y1 / RAYLEIGH_SCALE)) / 6.0
                b = (t1 - t0) * (math.exp(-y0 / AEROSOL_SCALE) + 4 * math.exp(-middle / AEROSOL_SCALE) + math.exp(-y1 / AEROSOL_SCALE)) / 6.0
                less = (1.0 - math.exp(-middle / RAYLEIGH_SCALE)) * RAYLEIGH_SCALE * up
                for k in range(3):
                    tr, tm = ray[k] * a, mie[k] * b
                    tau = tr + tm
                    # sun_light is the sun's at the valley; higher up there is a little more of it, bluer.
                    sun = sun_light[k] * math.exp(less * ray[k])
                    # Light scattered more than once: the mean of what comes down from the sky and up from the ground (a sixth of what falls on it).
                    ambient = 0.5 / math.pi * (sky_light[k] + 0.16 * (sun_light[k] * sun_dir[1] + sky_light[k]))
                    source = (sun * pr + ambient) * tr + (sun * pm + ambient) * tm
                    added[i, j, k] += through[i, j, k] * source * ((1.0 - math.exp(-tau)) / tau if tau > 1e-6 else 1.0)
                    through[i, j, k] *= math.exp(-tau)
    return through, added


def air(radiance, distance, directions, height=1.25):
    """The picture with the air before it. distance: metres along the ray, inf for the sky."""
    sky = ~np.isfinite(distance)
    # The sky's rays end where the air does (some 60 km up); level ones are held to 400 km, about what the Earth's curve leaves them.
    end = np.minimum(60000.0 / np.maximum(directions[..., 1], 1e-3), 400000.0)
    shape = directions.shape
    through, added = light_of_the_air(directions.astype(np.float32), np.where(sky, end, distance).astype(np.float32), float(height), 14, SUN, SUN_LIGHT, SKY_LIGHT, RAYLEIGH, AEROSOL,
                                      np.empty(shape, np.float32), np.empty(shape, np.float32))
    return np.where(sky[..., None], 0.0, radiance) * through + added


def film(radiance, exposure=1.0):
    """Scene light to screen: an 18 % grey card in the open falls on mid grey, highlights roll off (Hill's fit of the ACES curve, softened)."""
    x = np.maximum(radiance, 0.0) * exposure * 0.18 / (0.18 * (SUN_LIGHT.mean() * SUN[1] + SKY_LIGHT.mean()) / math.pi)
    into = np.array([[0.59719, 0.35458, 0.04823], [0.07600, 0.90834, 0.01566], [0.02840, 0.13383, 0.83777]])
    back = np.array([[1.60475, -0.53108, -0.07367], [-0.10208, 1.10813, -0.00605], [-0.00327, -0.07276, 1.07602]])
    v = (x * 1.55) @ into.T
    v = (v * (v + 0.0245786) - 0.000090537) / (v * (0.983729 * v + 0.4329510) + 0.238081)
    y = np.clip(v @ back.T, 0, 1)
    return np.where(y <= 0.0031308, y * 12.92, 1.055 * np.power(np.maximum(y, 1e-9), 1 / 2.4) - 0.055)


def rays(width, height, fov, eye, look):
    """Unit vectors of a camera's pixels (vertical field of view, degrees; y up, the game's axes) and the cosine to its axis."""
    eye, look = np.array(eye, float), np.array(look, float)
    f = (look - eye) / np.linalg.norm(look - eye)
    right = np.cross(f, [0.0, 1.0, 0.0])
    right /= np.linalg.norm(right)
    up = np.cross(right, f)
    t = math.tan(math.radians(fov) / 2)
    y = (1.0 - (np.arange(height) + 0.5) / height * 2.0) * t
    x = ((np.arange(width) + 0.5) / width * 2.0 - 1.0) * t * width / height
    d = f + x[None, :, None] * right + y[:, None, None] * up
    length = np.linalg.norm(d, axis=-1, keepdims=True)
    return d / length, 1.0 / length[..., 0]
