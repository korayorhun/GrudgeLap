"""What the chase view looks at all the time and the cars' models leave out: python car_outside.py [key ...] [to=<folder>] writes Import/Cars/outside/<key>.glb and <key>.json, which
cars_join.py hangs on the car (the number plates come from car_plates.py, the tail lamps from car_lamps.py).

  exhausts   round tips with a rolled lip and soot inside, in place of octagons and closed chrome dishes; a dark throat in the shaped tips that stay
  tyres      a side with ribs and a knurled band (no lettering: the models' tyres carried makers' names in white), five straight grooves and blocks across the tread, on
             the old tyre's own size, seated on the rim's edge as measured
  discs      a brake disc with its hat behind the spokes where the model has a plate in the wheel's paint
  valves     a rubber stem in the rim's lip
  gaps       black mesh behind openings through which the road shone
  nets       black mesh laid over the sheet that closes an opening, in place of wires thinner than a pixel, which flickered as white dashes
  closed     a soot-black sheet in an opening: the Testarossa's tail, where 126,000 triangles of wire net let the sun in and the sky out, seen as white dots and as blue flecks on the bumper's edge
  bars       the wide bars of a grille in a material of their own, so that paint.py can give them another finish than the rest of the black trim
  door gaps  a matt black ribbon over slits narrower than a pixel (car_gaps.py)
  fins       plates that stand on edge in the air under the tail, made thicker and dull: as thin as a pixel and as bright as a mirror they flickered
  rods       an aerial as thick as a pixel of the chase view: the model's own, thinner towards its end, had a gap in every picture, each time at another height
  shield     a black dish behind a steel wheel's holes, through which the day shone
  window     the upright pane behind the seats with the black rubber round it (car_window.py)
  belly      the underside's faces once more, looking up: the engine's sun passes the backs of faces, and what fell in at a lamp's edge lay in the car's shadow as light dashes

Everything carries its colour in small pictures of its own, so that the level leaves it as it is (world/paint.py lays road dust over whatever is one flat value, which
would turn soot into brown paint). All measures are taken from the models, so a changed model moves its parts along."""
import json
import math
import os
import re
import sys

from scipy.spatial import cKDTree

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import car_arches  # noqa: E402
import car_gaps  # noqa: E402
import car_headlamps as headlamps  # noqa: E402
import car_lamps as lamps  # noqa: E402
import car_plates as plates  # noqa: E402
import car_rims as rims_made  # noqa: E402
import car_trim  # noqa: E402
import car_window  # noqa: E402
import cars_join  # noqa: E402
from car_plates import Car, File, Mesh, OUT, ndi, noise, np, read_accessor, step, unit  # noqa: E402

DUST = np.array((0.27, 0.225, 0.175), np.float32)

# Regions of the small parts' sheet (u0, v0, u1, v1; v down). Round parts run their circumference along u, which repeats.
SMALL = {"steel": (0, 0.00, 1, 0.15), "aged": (0, 0.16, 1, 0.31), "soot": (0, 0.32, 1, 0.47), "disc": (0, 0.48, 1, 0.67), "hat": (0, 0.68, 1, 0.76), "mesh": (0, 0.77, 0.5, 1.0), "rubber": (0.51, 0.77, 1, 1.0)}

CARS = {
    # tips: middle of the lip (metres, car frame), radius, length, finish, the axis it points along; drop: what they replace; finish: a rim's paint where the model's own is
    # none that a wheel has (colour, metal, roughness: silver paint is metal in lacquer); valve: a stem in the rim's lip; rim: a new one (car_rims.py) for the material old;
    # grow: the rim made larger about its axle, where the model's is too small for the tyre's size (the BRZ's 215/45 R17: a 17 inch rim's edge stands 235 mm from the axle, its own stood at 204).
    "flat12": dict(tips=[((x, -0.3135, 2.030), 0.0355, 0.24, "steel", (0, -0.02, 1)) for x in (-0.5085, -0.4300, 0.4350, 0.5125)], belly=dict(node="^Object_53$", material="^tire$", low=(-0.95, -0.50, -2.40), high=(0.95, -0.20, 2.40)),   # the same part has the bulkheads and a plate behind the dashboard: looking up, that plate stood before the vents and the glovebox
                   drop=[{"node": "^Object_22$", "material": "^metel$", "box": [[-0.57, -0.38, 1.70], [-0.35, -0.25, 2.10]]}, {"node": "^Object_22$", "material": "^metel$", "box": [[0.35, -0.38, 1.70], [0.57, -0.25, 2.10]]},
                         {"node": "^Object_10[6-9]$", "material": "^black_blactec$"}],
                   closed=[(-0.5245, 0.5245, -0.100, 0.128, 1.931)], bars=dict(node="^Object_51$", material="^black_blactec$", wide=1.7, name="TailSlats", base=(0.022, 0.022, 0.024), rough=0.40),
                   window={"node": "^Object_40$", "material": "^GLP_Glass$"},      # the model's own pane, which gives the new one its place and leaves the car
                   tyre={"material": "^tire$"}, disc=dict(x=(0.0705, 0.0615), inner=0.074, outer=0.1585), valve=True, finish={"weels": ((0.52, 0.525, 0.53), 1.0, 0.33)}),
    "v8": dict(throats=[((x, -0.300), 0.18, dict(node="^Object_128$")) for x in (0.62, -0.62)], belly=dict(node="^Object_102$", material=r"^floor\.black$")),
    "458": dict(tips=[((x, -0.2985, 2.028), 0.0435, 0.20, "steel", (0, -0.03, 1)) for x in (-0.1130, 0.0035, 0.1200)], drop=[{"node": "^TailPipe"}, {"node": "^Grille(Front|Rear)$"}, {"node": "^Diffuser_2$", "material": "^CarbonFibre"}], tyre={"node": "^Tyre(Wall)?_"}, valve=True, fins=dict(node="^Diffuser_2$", material="^CarbonFibre", thick=0.022),
                belly=dict(material="^(RearFibreSurroundings|WheelArches)"),      # the diffuser's floor and the arches' liners, which let the sun through as light flecks in the car's shadow
                nets=[(True, (-0.850, -0.290, 0.045, 0.210), {"node": "^InnerShellRear$", "material": "^DiffuseBlockers"}), (True, (0.290, 0.850, 0.045, 0.210), {"node": "^InnerShellRear$", "material": "^DiffuseBlockers"}),
                      (False, (-0.730, -0.130, -0.440, -0.245), {"node": "^InnerShell$", "material": "^DiffuseBlockers"}), (False, (0.130, 0.730, -0.440, -0.245), {"node": "^InnerShell$", "material": "^DiffuseBlockers"})]),
    "brz": dict(tips=[((x, -0.322, 2.130), 0.0440, 0.22, "steel", (0, -0.05, 1)) for x in (-0.312, 0.312)], tyre={"material": "^tyre$"}, grow=1.15, disc=dict(x=(0.0110, 0.0110), inner=0.080, outer=0.1580), valve=True, arches=(0.3135, 0.120)),
    "hothatch": dict(tips=[((-0.480, -0.352, 2.030), 0.0250, 0.34, "aged", (0.0, -0.10, 1))], drop=[{"material": "^uv_2$", "box": [[-0.57, -0.44, 1.45], [-0.28, -0.285, 2.02]]}], tyre={"material": "^uv_2$", "triangles": 9216}, rim=dict(old="^rims$", edge=0.2125, back=-0.095), valve=True),
    # The rear window's heating wires, 2.7 mm wide, go without another in their place: half a pixel wide they were dark dashes that stood elsewhere in every picture.
    "five": dict(tyre={"material": "^Tire$"}, valve=True, rods=[((-0.0002, 0.7300, 0.7424), (-0.0002, 1.1044, 0.9548), 0.0050, "rubber")],
                 drop=[{"node": "^Heating threads", "material": "^Chrome_Detail$"}, {"material": "^detail_1$", "box": [[-0.02, 0.7392, 0.73], [0.02, 1.12, 0.97]]}]),
    "turbohatch": dict(tyre={"material": "^Tyre(Wall|Tread)$"}, valve=True, gaps=[(-0.36, 0.36, -0.435, -0.335), (0.51, 0.66, -0.435, -0.325), (-0.66, -0.51, -0.435, -0.325)]),
    "estate": dict(tips=[((-0.455, -0.428, 2.335), 0.0185, 0.36, "aged", (0.0, -0.07, 1))], tyre={"material": "^Pneu$", "beyond": 0.14},     # nearer the axle the same black stands behind the rim's holes
                   drop=[{"node": "^Object_13_FL@13$"}],                  # a second black disc at the left rear wheel, which does not turn
                   shield=dict(inner=0.030, edge=(0.150, 0.1595), back=0.0050, lip=0.0310), belly=dict(node="^Object_46$", material="^GLP_Paint$", low=(-0.80, -0.45, -1.70), high=(0.80, -0.12, 2.40), lift=0.015)),
    "fleet": dict(throats=[((x, -0.352), 0.18, dict(material="^mat_chrome$")) for x in (0.57, -0.57)], belly=dict(material="^mat_bottom$")),
    "clio": dict(tyre={"material": "^Material.002$"}, finish={"Enjoliveurs": ((0.37, 0.375, 0.38), 0.8, 0.36)}, rods=[((0.0136, 0.8070, 1.4443), (0.0099, 1.0085, 1.6748), 0.0050, "rubber")],
                 drop=[{"material": "^Dchet$", "box": [[-0.03, 0.812, 1.43], [0.06, 1.03, 1.70]]}]),
}


# --- pictures -------------------------------------------------------------------------------------------------------------------------------------------------------------
def normals(height, kx, ky):
    """The normal map (green up) of a height in millimetres on texels of 1/kx by 1/ky millimetres; it repeats along u."""
    wide = np.concatenate([height[:, -2:], height, height[:, :2]], 1)
    gx, gy = (np.gradient(wide, axis=1) * kx)[:, 2:-2], (np.gradient(wide, axis=0) * ky)[:, 2:-2]
    n = np.dstack([-gx, gy, np.ones_like(gx)])
    return n / np.linalg.norm(n, axis=2, keepdims=True) * 0.5 + 0.5


def small_maps(size=1024):
    """Polished and aged steel, soot, a brake disc and its hat, black mesh, rubber."""
    W = H = size
    base, orm = np.full((H, W, 3), 0.02, np.float32), np.tile(np.array((1.0, 0.6, 0.0), np.float32), (H, W, 1))
    height = np.zeros((H, W), np.float32)
    n = lambda b, s, lo, hi, a=1.0, c=1.0: noise(H, W, b, 7000 + s, lo, hi, a, c).astype(np.float32)
    grain, cloud, long = n(0.7, 1, 30, 400), n(1.4, 2, 2, 30), n(0.9, 3, 3, 200, 25.0, 1.0)
    mix = lambda a, b, t: a * (1 - t[..., None]) + np.asarray(b, np.float32) * t[..., None]

    def put(name, colour, rough, metal, tall=None, shade=None):
        u0, v0, u1, v1 = SMALL[name]
        y0, y1, x0, x1 = round(v0 * H), round(v1 * H), round(u0 * W), round(u1 * W)
        v, u = np.mgrid[0:y1 - y0, 0:x1 - x0].astype(np.float32)
        v, u = (v + 0.5) / (y1 - y0), (u + 0.5) / (x1 - x0)
        cut = (slice(y0, y1), slice(x0, x1))
        g, c, l = grain[cut], cloud[cut], long[cut]
        base[cut] = np.clip(colour(u, v, g, c, l), 0, 1)
        orm[cut] = np.dstack([np.clip(shade(u, v, g, c, l), 0, 1) if shade else np.ones_like(u), np.clip(rough(u, v, g, c, l), 0.04, 1), np.clip(metal(u, v, g, c, l), 0, 1)])
        if tall:
            height[cut] = tall(u, v, g, c, l)

    one = lambda c, like: np.ones(like.shape + (3,), np.float32) * np.array(c, np.float32)
    # v runs from the lip (0) into the car (1): the tip's own heat has tinted it towards the back, rain and soot spotted it. Smoother than 0.3 its rolled lip, a few millimetres of it in the sun, was a
    # white spark on the bumper in single pictures of the chase view.
    put("steel", lambda u, v, g, c, l: mix(mix(mix(one((0.60, 0.595, 0.585), v), (0.42, 0.335, 0.235), step(v, 0.45, 1.0) * 0.6), DUST, np.clip(0.07 + 0.06 * c, 0, 0.3)), (0.05, 0.045, 0.04), step(0.05 - v + 0.012 * c, 0.0, 0.03) * 0.5),
        lambda u, v, g, c, l: 0.32 + 0.05 * c + 0.03 * g + 0.10 * v, lambda u, v, g, c, l: 1.0 - np.clip(0.07 + 0.06 * c, 0, 0.3))
    rust = lambda v, g, c: step(0.55 * c + 0.45 * g + 0.8 * v, 0.55, 1.35)
    put("aged", lambda u, v, g, c, l: mix(mix(one((0.34, 0.325, 0.305), v), (0.105, 0.052, 0.026), rust(v, g, c) * 0.9), DUST, np.clip(0.16 + 0.10 * c, 0, 0.5)),
        lambda u, v, g, c, l: 0.48 + 0.30 * rust(v, g, c) + 0.05 * g, lambda u, v, g, c, l: (1.0 - 0.85 * rust(v, g, c)) * (1 - np.clip(0.16 + 0.10 * c, 0, 0.5)), lambda u, v, g, c, l: 0.05 * g + 0.10 * rust(v, g, c))
    put("soot", lambda u, v, g, c, l: one((1, 1, 1), v) * ((0.030 + 0.016 * np.clip(c, -1, 1)) * np.exp(-v / 0.10) + 0.0045)[..., None] * np.array((1.0, 0.90, 0.80), np.float32),
        lambda u, v, g, c, l: 0.93 + 0.03 * g, lambda u, v, g, c, l: np.zeros_like(v), None, lambda u, v, g, c, l: np.exp(-v / 0.30))
    # v runs from the hat out to the edge: the pads have turned bright rings into the iron, both borders rust.
    edge = lambda v: np.maximum(step(0.07 - v, 0, 0.05), step(v - 0.95, 0, 0.03))
    put("disc", lambda u, v, g, c, l: mix(one((0.44, 0.43, 0.42), v) * (1 + 0.10 * l)[..., None], (0.13, 0.066, 0.036), np.clip(edge(v) + 0.05 * step(c, 0.8, 2.0), 0, 1)),
        lambda u, v, g, c, l: 0.33 + 0.05 * l + 0.4 * edge(v), lambda u, v, g, c, l: 1.0 - 0.8 * edge(v), lambda u, v, g, c, l: 0.035 * l)
    put("hat", lambda u, v, g, c, l: mix(one((0.080, 0.074, 0.068), v), (0.12, 0.062, 0.034), np.clip(0.30 + 0.35 * c, 0, 0.85)), lambda u, v, g, c, l: 0.74 + 0.06 * g, lambda u, v, g, c, l: 0.15 + 0 * v, lambda u, v, g, c, l: 0.06 * g)
    put("rubber", lambda u, v, g, c, l: mix(one((0.020, 0.020, 0.020), v), DUST, np.clip(0.06 + 0.04 * c, 0, 0.3)), lambda u, v, g, c, l: 0.72 + 0.05 * g, lambda u, v, g, c, l: 0 * v, lambda u, v, g, c, l: 0.01 * g)

    def comb(u, v):
        """A honeycomb: 0 in a hole, 1 on its walls; 16 holes across the patch."""
        x, y = u * 16.0, v * 16.0 * (SMALL["mesh"][3] - SMALL["mesh"][1]) / 0.5
        a = np.stack([np.mod(x, 1.0) - 0.5, np.mod(y, 1.7320508) - 0.8660254], -1)
        b = np.stack([np.mod(x - 0.5, 1.0) - 0.5, np.mod(y - 0.8660254, 1.7320508) - 0.8660254], -1)
        q = np.abs(np.where((np.hypot(a[..., 0], a[..., 1]) < np.hypot(b[..., 0], b[..., 1]))[..., None], a, b))
        return step(np.maximum(q[..., 0], q @ np.array((0.5, 0.8660254))), 0.375, 0.43).astype(np.float32)
    put("mesh", lambda u, v, g, c, l: mix(one((0.0025, 0.0025, 0.0025), v), (0.028, 0.027, 0.026), comb(u, v)), lambda u, v, g, c, l: 0.95 - 0.42 * comb(u, v), lambda u, v, g, c, l: 0 * v, lambda u, v, g, c, l: 1.6 * ndi.gaussian_filter(comb(u, v), 1.6),
        lambda u, v, g, c, l: 0.1 + 0.9 * comb(u, v))
    return {"base": base, "orm": orm, "normal": normals(height, 4.0, 4.0)}


SIDE, TREAD = (0.0, 0.42), (0.43, 1.0)                                # the tyre's sheet: v from the rim's edge to the shoulder, v across the tread
TILES, PITCHES = 6, 10                                                # the sheet goes six times round the tyre, ten blocks on each


def tyre_maps(size=1024):
    """A road tyre of no maker: height in millimetres first, then what the road has done to it."""
    W = H = size
    base, orm, height = np.zeros((H, W, 3), np.float32), np.zeros((H, W, 3), np.float32), np.zeros((H, W), np.float32)
    n = lambda b, s, lo, hi, a=1.0, c=1.0: noise(H, W, b, 8000 + s, lo, hi, a, c).astype(np.float32)
    grain, cloud, rings = n(0.6, 1, 40, 500), n(1.0, 2, 3, 60), n(0.8, 3, 4, 300, 30.0, 1.0)
    u = (np.arange(W, dtype=np.float32) + 0.5) / W
    # Blocks of slightly unequal length, as real treads have them against the hum.
    warp = u * PITCHES + 0.16 * np.sin(2 * math.pi * u) + 0.09 * np.sin(2 * math.pi * 3 * u + 1.0)
    # The side.
    y0, y1 = round(SIDE[0] * H), round(SIDE[1] * H)
    v = ((np.arange(y1 - y0, dtype=np.float32) + 0.5) / (y1 - y0))[:, None]
    h = np.zeros((y1 - y0, W), np.float32)
    ridge = lambda at, wide, tall: tall * np.exp(-((v - at) / wide) ** 4)
    for at, wide, tall in ((0.085, 0.010, 0.7), (0.135, 0.006, 0.5), (0.245, 0.007, 0.7), (0.590, 0.007, 0.7), (0.640, 0.005, 0.4), (0.735, 0.005, 0.5)):
        h += ridge(at, wide, tall)
    knurl = (0.5 + 0.5 * np.cos(2 * math.pi * 132 * u))[None] * 0.55
    # The band between two ridges: knurled over most of the round, plain where a maker's name would stand.
    plain = step(np.abs(np.mod(u * 1.0 + 0.5, 1.0) - 0.5), 0.17, 0.175)[None]
    band = step(v, 0.262, 0.270) * (1 - step(v, 0.560, 0.568))
    h += band * (knurl * plain + 0.15 * (1 - plain))
    slot = lambda w: step(np.abs(np.mod(warp, 1.0) - 0.5), w, w + 0.035)[None]
    h -= 2.4 * (1 - slot(0.085)) * step(v, 0.80, 0.84)
    h += 0.6 * step(v, 0.775, 0.795)
    # Rubber gives back 2 % of the light and its dust makes 3 of them. With 6, as first made, the tyres stood on the asphalt as light as the asphalt itself.
    side_dust = np.clip(0.05 + 0.020 * cloud[y0:y1] + 0.020 * rings[y0:y1] + 0.08 * step(0.10 - v, 0, 0.10) + 0.03 * step(v, 0.76, 0.95), 0, 0.6)
    height[y0:y1] = h
    base[y0:y1] = np.array((0.0220, 0.0217, 0.0213), np.float32) * (1 - side_dust[..., None]) + np.array((0.225, 0.200, 0.170), np.float32) * side_dust[..., None]
    orm[y0:y1] = np.dstack([1 - 0.5 * np.clip(-h / 2.4, 0, 1), 0.84 + 0.03 * grain[y0:y1] + 0.10 * side_dust, np.zeros_like(h)])
    # The tread.
    y0, y1 = round(TREAD[0] * H), H
    v = ((np.arange(y1 - y0, dtype=np.float32) + 0.5) / (y1 - y0))[:, None]
    deep = np.zeros((y1 - y0, W), np.float32)
    for at, wide in ((0.185, 0.020), (0.390, 0.024), (0.610, 0.024), (0.815, 0.020)):
        deep = np.maximum(deep, 1 - step(np.abs(v - at), wide - 0.006, wide + 0.004))
    for low, high, shift, slant, wide in ((-0.1, 0.185, 0.0, 0.55, 0.070), (0.185, 0.390, 0.45, 0.95, 0.045), (0.610, 0.815, 0.10, 0.95, 0.045), (0.815, 1.1, 0.55, 0.55, 0.070)):
        lean = warp[None] + shift + slant * (v - low) / 0.2
        cut = 1 - step(np.abs(np.mod(lean, 1.0) - 0.5), wide, wide + 0.03)
        deep = np.maximum(deep, 0.8 * cut * (v > low) * (v < high))
        sipe = 1 - step(np.abs(np.mod(lean + 0.5, 1.0) - 0.5), 0.008, 0.030)
        deep = np.maximum(deep, 0.35 * sipe * (v > low) * (v < high))
    fine = 1 - step(np.abs(np.mod(warp[None] * 2 + 1.2 * v, 1.0) - 0.5), 0.016, 0.055)
    deep = np.maximum(deep, 0.35 * fine * (np.abs(v - 0.5) < 0.085))
    height[y0:y1] = -5.0 * deep + 0.05 * grain[y0:y1]
    worn = np.clip(0.10 + 0.020 * cloud[y0:y1] + 0.022 * rings[y0:y1], 0, 0.5) * (1 - deep)
    base[y0:y1] = np.array((0.0220, 0.0217, 0.0213), np.float32) * (1 - 0.55 * deep[..., None]) * (1 - worn[..., None]) + np.array((0.115, 0.105, 0.095), np.float32) * worn[..., None]
    orm[y0:y1] = np.dstack([1 - 0.75 * deep, np.full_like(deep, 0.90), np.zeros_like(deep)])
    height = np.concatenate([ndi.gaussian_filter1d(ndi.gaussian_filter1d(height[:y0], 0.7, 0), 0.7, 1, mode="wrap"), ndi.gaussian_filter1d(ndi.gaussian_filter1d(height[y0:], 0.7, 0), 0.7, 1, mode="wrap")])
    return {"base": np.clip(base, 0, 1), "orm": np.clip(orm, 0, 1), "normal": normals(height, 3.4, 3.6)}


# --- parts ----------------------------------------------------------------------------------------------------------------------------------------------------------------
def region(name, u, v):
    u0, v0, u1, v1 = SMALL[name]
    pad = 0.004
    return np.stack([u0 + (u1 - u0) * u, v0 + pad + (v1 - v0 - 2 * pad) * np.clip(v, 0, 1)], -1)


def turned(mesh, profile, places, around=48, repeat=1.0, shade=None):
    """A turned part round z: profile = [(radius, height)], places(i) -> (region or None, v); hard edges where a point is given twice. Texture runs once round (repeat)."""
    a = np.linspace(0, 2 * math.pi, around + 1)
    ring = np.stack([np.cos(a), np.sin(a)], 1)
    p = np.array(profile, float)
    runs, start = [], 0
    for i in range(1, len(p) + 1):
        if i == len(p) or np.allclose(p[i], p[i - 1]):
            runs.append((start, i))
            start = i
    for lo, hi in runs:
        q = p[lo:hi]
        if len(q) < 2:
            continue
        d = np.gradient(q, axis=0)
        n2 = unit(np.stack([d[:, 1], -d[:, 0]], 1))
        rings = np.stack([np.c_[ring * r, np.full(around + 1, z)] for r, z in q])
        normal = np.stack([np.c_[ring * m[0], np.full(around + 1, m[1])] for m in n2])
        uv = np.stack([region(places[lo + k][0], a / (2 * math.pi) * repeat, np.full(around + 1, places[lo + k][1])) for k in range(hi - lo)])
        c = np.ones((hi - lo, around + 1)) if shade is None else np.repeat(np.array(shade[lo:hi], float)[:, None], around + 1, 1)
        # The normal stands to the right of the profile's way, so the profile runs from the back over the outside to the lip and in again.
        mesh.strip(rings, normal, uv, c, closed=False)


def frame(at, axis):
    """A matrix whose z runs along axis."""
    z = unit(np.array(axis, float))
    x = unit(np.cross((0.0, 1.0, 0.0), z))
    m = np.eye(4)
    m[:3, :3] = np.stack([x, np.cross(z, x), z], 1)
    m[:3, 3] = at
    return m


def tip(at, r, length, finish, axis):
    """An exhaust's end: outside, a rolled lip, soot inside down to where nothing can be seen any more."""
    wall = 0.0022 if finish == "aged" else 0.0036
    lip = [(r + wall * 0.55 * math.sin(t), -wall * 0.6 + wall * 1.0 * math.cos(t)) for t in np.linspace(math.pi * 0.62, 0.0, 6)]
    roll = [(r - wall + wall * 0.9 * math.cos(t), wall * 0.4 * 1.0 + wall * 0.0 - (1 - math.sin(t)) * wall * 0.9) for t in np.linspace(math.pi * 0.42, math.pi * 1.0, 6)]
    outside = [(r, -length), (r, -length * 0.6), (r, -length * 0.25), (r, -0.012)] + lip
    inside = [(roll[-1][0] - 0.0004, roll[-1][1] - 0.002), (r - wall * 1.7, -0.010), (r - wall * 1.7, -0.030), (r - wall * 1.7, -0.070), (r - wall * 1.7, -0.16), (0.0005, -0.165)]
    profile = outside + roll + [roll[-1]] + inside
    deep = lambda z: min(max(-z / 0.16, 0.0), 1.0)
    places = [(finish, min(max(-z / length, 0.0), 1.0) * 0.96 + 0.02) for _, z in outside] + [(finish, 0.02)] * len(roll) + [("soot", 0.0)] + [("soot", deep(z)) for _, z in inside]
    shade = [0.55, 0.9] + [1.0] * (len(profile) - 2)
    mesh = Mesh()
    turned(mesh, profile, places, 56, 1.0, shade)
    return mesh.placed(frame(at, axis))


def rod(foot, top, r, finish):
    """A round rod of one thickness from foot to top, rounded at its end."""
    way = np.subtract(top, foot)
    long = float(np.linalg.norm(way))
    profile = [(r, 0.0), (r, long / 2), (r, long - r)] + [(r * math.cos(t), long - r + r * math.sin(t)) for t in np.linspace(0, math.pi / 2, 5)[1:]]
    mesh = Mesh()
    turned(mesh, profile, [(finish, 0.02 + 0.96 * z / long) for _, z in profile], 14)
    return mesh.placed(frame(foot, way))


def throat(car, at, reach, part):
    """The dark inside of a shaped tip (part: the rule that picks it): a cup of soot in its hollow, drawn along the opening's own outline just behind the lip. Returns the
    rows of the cup and its size."""
    (x, y), cell = at, 0.0015
    box = (x - reach, x + reach, y - 0.085, y + 0.085)
    mine = car.pick(**part)
    gx, gy, z = car.skin(*box, True, cell, mine)
    _, _, other = car.skin(*box, True, cell, ~mine)
    seen = np.isfinite(z) & (np.nan_to_num(z, nan=-9.0) >= np.nan_to_num(other, nan=-9.0) - 1e-4) & (z > np.nanmax(z) - 0.25)
    # The lip: the plane that rests on the part's foremost places.
    q = np.c_[gx[seen], gy[seen], np.ones(seen.sum())]
    front = np.ones(len(q), bool)
    for _ in range(25):
        k, *_ = np.linalg.lstsq(q[front], z[seen][front], rcond=None)
        front = z[seen] > q @ k - 0.006
    plane = lambda p: p[:, 0] * k[0] + p[:, 1] * k[1] + k[2]
    deep = np.zeros(z.shape, bool)
    deep[seen] = q @ k - z[seen] > 0.016
    label, count = ndi.label(ndi.binary_opening(deep, iterations=2))
    here = label[int(np.argmin(np.abs(gy[:, 0] - y))), int(np.argmin(np.abs(gx[0] - x)))]
    if not count or not here:
        return None
    mask = ndi.binary_fill_holes(label == here)
    i, j = np.nonzero(mask)
    middle = np.array((gx[i, j].mean(), gy[i, j].mean()))
    far = []
    for t in np.linspace(0, 2 * math.pi, 72, endpoint=False):
        d = np.arange(0.0, 2 * reach, cell * 0.5)
        a, b = np.round((middle[0] + d * math.cos(t) - gx[0, 0]) / cell).astype(int), np.round((gy[0, 0] - middle[1] - d * math.sin(t)) / cell).astype(int)
        good = (a >= 0) & (b >= 0) & (a < mask.shape[1]) & (b < mask.shape[0])
        good[good] = mask[b[good], a[good]]
        far.append(((math.cos(t), math.sin(t)), d[np.argmin(good)] if not good.all() else d[-1]))
    way, far = np.array([w for w, _ in far]), ndi.gaussian_filter1d(np.array([f for _, f in far]), 0.8, mode="wrap")
    # The outer rings lie level at 15 mm, so the cup meets the tip's wall along one clean line; further in it stays before the old hollow's own floor.
    floor = np.full(z.shape, 9.0)
    floor[seen] = q @ k - z[seen]
    floor = ndi.minimum_filter(floor, 7)
    rows = []
    for f, depth in ((1.12, 0.0150), (1.0, 0.0150), (0.93, 0.0165), (0.85, 0.020), (0.65, 0.030), (0.35, 0.036), (0.0, 0.037)):
        p = middle + way * far[:, None] * f
        if f < 1:
            i, j = np.rint((gy[0, 0] - p[:, 1]) / cell).astype(int).clip(0, z.shape[0] - 1), np.rint((p[:, 0] - gx[0, 0]) / cell).astype(int).clip(0, z.shape[1] - 1)
            depth = np.clip(floor[i, j] - 0.0015, 0.0150, depth)
        rows.append(np.c_[p, plane(p) - depth])
    return np.stack([np.r_[r, r[:1]] for r in rows]), 1000 * np.ptp(way * far[:, None], axis=0)


def tyre(R, half, rim, face, back, around=TILES * 20):
    """A tyre round x: R its radius, half its half width, rim the radius of the rim's edge, face and back the places across of the rim's outer and inner edge."""
    S = R - rim

    def side(x0, s):
        b = max(half, abs(x0) + 0.003)
        shoulder = min(0.30 * S, 0.020)
        pts = [(x0 - s * 0.011, rim - 0.013), (x0 - s * 0.002, rim - 0.002), (x0 + s * 0.0015, rim + 0.0012), (x0 + s * 0.0040, rim + 0.0060), (x0 + s * 0.0044, rim + 0.0100), (x0 + s * 0.0026, rim + 0.0150)]
        pts += [(s * b - s * k, rim + f * S) for f, k in ((0.34, 0.0020), (0.46, 0.0003), (0.56, 0.0), (0.68, 0.0018))]
        pts += [(s * (b - 0.0055), R - shoulder * 1.02), (s * (b - 0.0055 - shoulder * 0.28), R - shoulder * 0.42), (s * (b - 0.0055 - shoulder * 0.75), R - shoulder * 0.12), (s * (b - 0.0055 - shoulder * 1.45), R - 0.0012)]
        pts = [q for i, q in enumerate(pts) if i < 6 or q[1] > pts[5][1] + 0.002]
        p = np.array(pts)
        d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
        t = np.unique(np.r_[np.linspace(0, d[-1], 30), d])
        # Smooth through the points, without overshoot.
        from scipy.interpolate import PchipInterpolator
        return np.c_[PchipInterpolator(d, p[:, 0])(t), PchipInterpolator(d, p[:, 1])(t)], t
    out, inn = side(face, 1.0), side(back, -1.0)
    mesh = Mesh()
    a = np.linspace(0, 2 * math.pi, around + 1)

    def skin(q, v, flip):
        d = np.gradient(q, axis=0)
        n = unit(np.stack([d[:, 1], -d[:, 0]], 1)) * (-1 if flip else 1)     # (across, outward)
        ring = lambda e: np.stack([np.full(around + 1, e[0]), e[1] * np.cos(a), e[1] * np.sin(a)], 1)
        rings, normal = np.stack([ring(e) for e in q]), np.stack([ring(e) for e in n])
        uv = np.stack([np.c_[a / (2 * math.pi) * TILES, np.full(around + 1, w)] for w in v])
        mesh.strip(rings if flip else rings[::-1], normal if flip else normal[::-1], uv if flip else uv[::-1], closed=False)
    lim = lambda a_, t: a_[0] + 0.003 + (a_[1] - a_[0] - 0.006) * t
    skin(out[0], lim(SIDE, out[1] / out[1][-1]), False)
    skin(inn[0], lim(SIDE, inn[1] / inn[1][-1]), True)
    x = np.linspace(out[0][-1, 0], inn[0][-1, 0], 9)
    s = (x - x[-1]) / (x[0] - x[-1]) * 2 - 1
    r = out[0][-1, 1] + 0.0012 * (1 - np.abs(s) ** 2.5)
    skin(np.c_[x, r], lim(TREAD, np.linspace(0, 1, 9)), False)
    # Inside out (as first made for 0.91) the engine leaves out the near wall and shows the far one from within: the road shone through the wheel.
    p, _, _, _, t = mesh.arrays()
    face = np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]])
    middle = p[t].mean(1)
    core = unit(np.c_[np.zeros(len(middle)), middle[:, 1:]]) * (R - 0.5 * S) + np.array(((out[0][:, 0].max() + inn[0][:, 0].min()) / 2, 0, 0))
    away = np.einsum("ij,ij->i", middle - core, face) > 0
    assert away.mean() > 0.95, f"the tyre is inside out: {away.mean():.0%} of its faces look outwards"
    return mesh


def disc(x, inner, outer, bore=0.034):
    """A brake disc and its hat, towards the spokes (+x): the rubbing ring at x, the hat 12 mm out from it."""
    mesh = Mesh()
    ring = [(outer, -0.022), (outer, -0.002), (outer, -0.002), (outer - 0.002, 0.0), (outer - 0.002, 0.0), (outer * 0.5 + inner * 0.5, 0.0), (inner, 0.0), (inner, 0.0)]
    hat = [(inner - 0.001, 0.0), (inner - 0.004, 0.010), (inner - 0.008, 0.013), (inner * 0.55, 0.013), (bore, 0.013)]
    v = lambda r: (r - inner) / (outer - inner)
    turned(mesh, ring + hat, [("hat", 0.1), ("hat", 0.4)] + [("disc", min(v(r), 0.99)) for r, _ in ring[2:]] + [("hat", 0.45 + 0.1 * i) for i in range(len(hat))], 72, 2.0, [0.5, 0.8] + [1.0] * 5 + [0.85] + [0.8, 0.9, 1, 1, 1])
    m = np.eye(4)
    m[:3, :3] = np.array([[0, 0, 1.0], [1.0, 0, 0], [0, 1.0, 0]])     # z -> x
    m[:3, 3] = (x, 0, 0)
    return mesh.placed(m)


def shield(inner, edge, back, lip):
    """What one sees through a steel wheel's holes: a black dish close behind the rim, from the radius `inner` out to the two of `edge`, `back` metres out from the hub, its border at `lip`."""
    mesh = Mesh()
    behind, front = [(inner, back - 0.0015), (edge[0], back + 0.0005), (edge[1], lip - 0.0015)], [(edge[1], lip), (edge[0], back + 0.0020), (inner, back)]
    profile = behind + [behind[-1], front[0]] + front
    turned(mesh, profile, [("soot", 0.2)] * len(profile), 48)
    m = np.eye(4)
    m[:3, :3] = np.array([[0, 0, 1.0], [1.0, 0, 0], [0, 1.0, 0]])     # z -> x
    return mesh.placed(m)


def valve():
    """A rubber stem with its cap, 32 mm, along z."""
    mesh = Mesh()
    p = [(0.0062, -0.006), (0.0062, 0.003), (0.0044, 0.009), (0.0036, 0.020), (0.0036, 0.022), (0.0036, 0.022), (0.0042, 0.0225), (0.0042, 0.031), (0.0034, 0.0325), (0.0003, 0.0328)]
    turned(mesh, p, [("rubber", 0.1 + 0.08 * i) for i in range(len(p))], 14)
    return mesh


def valve_seat(tri, rim, face, cell=0.002):
    """Where a valve stands in a right wheel: in the widest gap between the spokes, on the lip's inner side, 25 mm behind the rim's edge. Returns its matrix, or None."""
    low = -rim - 0.01
    n = int((rim + 0.01) * 2 / cell)
    # The wheel's foremost places as one looks at it from outside, as points strewn over its triangles.
    a, b, c = tri[:, 0], tri[:, 1], tri[:, 2]
    size = np.maximum(np.abs(b - a), np.abs(c - a)).max(1)
    front = np.full(n * n, -9.0)
    for lo, hi, k in ((0, 0.004, 3), (0.004, 0.012, 8), (0.012, 0.04, 24), (0.04, 9, 90)):
        g = (size >= lo) & (size < hi)
        u, v = (q.ravel()[None, :, None] for q in np.meshgrid((np.arange(k) + 0.5) / k, (np.arange(k) + 0.5) / k))
        for part in np.array_split(np.flatnonzero(g), max(1, int(g.sum()) * k * k // 3_000_000)):
            q = (a[part, None] + (b[part, None] - a[part, None]) * u) * (1 - v) + c[part, None] * v
            i = ((q[..., 1] - low) / cell).astype(int).clip(0, n - 1) * n + ((q[..., 2] - low) / cell).astype(int).clip(0, n - 1)
            np.maximum.at(front, i.ravel(), q[..., 0].ravel())
    turn, r = np.linspace(0, 2 * math.pi, 180, endpoint=False), np.arange(0.62 * rim, rim, 0.001)
    y, z = r[None] * np.cos(turn)[:, None], r[None] * np.sin(turn)[:, None]
    x = ndi.maximum_filter(front.reshape(n, n), 3)[((y - low) / cell).astype(int).clip(0, n - 1), ((z - low) / cell).astype(int).clip(0, n - 1)]
    open_ = ndi.gaussian_filter1d(np.clip(face - x[:, r < 0.86 * rim], 0, 0.12).mean(1), 3, mode="wrap")
    k = int(np.argmax(open_))
    behind = np.flatnonzero(x[k] < face - 0.025)
    if open_[k] < 0.035 or not len(behind):
        return None
    at = r[behind[-1]] - 0.005
    way = np.array((0.0, math.cos(turn[k]), math.sin(turn[k])))
    return frame(way * at + (max(x[k][behind[-1]], face - 0.050), 0, 0), np.array((0.95, 0, 0)) - way * 0.30)


def mirrored(mesh):
    """The same part for the left wheels: x turned round, the faces with it."""
    out = Mesh()
    p, n, uv, c, t = mesh.arrays()
    out.add(p * (-1, 1, 1), n * (-1, 1, 1), uv, t[:, ::-1], c)
    return out


def sphere(n):
    """n directions, evenly spread."""
    i = np.arange(n) + 0.5
    z, a = 1 - 2 * i / n, i * math.pi * (3 - math.sqrt(5))
    return np.stack([np.sqrt(1 - z * z) * np.cos(a), np.sqrt(1 - z * z) * np.sin(a), z], 1)


def hidden(tri, way, points, cells=320):
    """Which points lie behind something when one looks at the triangles against `way` from far off: a depth picture along it, asked once for every point."""
    z = unit(way)
    x = unit(np.cross(z, (0.0, 1.0, 0.0) if abs(z[1]) < 0.9 else (1.0, 0.0, 0.0)))
    m = np.stack([x, np.cross(z, x), z], 1)
    q, p = tri @ m, points @ m
    low, high = q[..., :2].reshape(-1, 2).min(0), q[..., :2].reshape(-1, 2).max(0)
    s = (cells - 1) / (high - low).max()
    q[..., :2] = (q[..., :2] - low) * s
    # Each triangle becomes rows of points from its longest side to the corner opposite, as many as its length and height in cells ask for; triangles of like measures go together.
    side = np.linalg.norm(np.roll(q[..., :2], -1, 1) - q[..., :2], axis=2)
    first = np.argmax(side, 1)
    row = np.arange(len(q))
    a, b, c = q[row, first], q[row, (first + 1) % 3], q[row, (first + 2) % 3]
    long = side[row, first]
    tall = np.abs((b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])) / np.maximum(long, 1e-9)
    steps = lambda d: np.where(d < 0.5, 1, np.ceil(1.4 ** np.ceil(np.log(np.maximum(d, 0.5) * 1.15 + 1) / math.log(1.4)))).astype(int)
    kind = steps(long) * 100_000 + steps(tall)
    best = np.full(cells * cells, -np.inf)
    for k in np.unique(kind):
        g = kind == k
        u, v = np.meshgrid((np.arange(k // 100_000) + 0.5) / (k // 100_000), (np.arange(k % 100_000) + 0.5) / (k % 100_000))
        u, v = u.ravel()[None, :, None], v.ravel()[None, :, None]
        h = (a[g, None] + (b[g, None] - a[g, None]) * u) * (1 - v) + c[g, None] * v
        i = np.rint(h[..., 0]).astype(int).clip(0, cells - 1) * cells + np.rint(h[..., 1]).astype(int).clip(0, cells - 1)
        np.maximum.at(best, i.ravel(), h[..., 2].ravel())
    i = np.rint((p[:, 0] - low[0]) * s).astype(int).clip(0, cells - 1) * cells + np.rint((p[:, 1] - low[1]) * s).astype(int).clip(0, cells - 1)
    return best[i] > p[:, 2] + 0.004


def daylight(tri, points, normals, rays=64):
    """How much of the sky each point of a right wheel sees (0 to 1) past the triangles; what lies on the car's side (-x) is taken for dark."""
    got, of = np.zeros(len(points)), np.full(len(points), 1e-6)
    for way in sphere(rays):
        w = np.clip(normals @ way, 0, 1)
        of += w
        if way[0] > -0.15:
            got += w * ~hidden(tri, way, points + normals * 0.001)
    return got / of


def as_before(known, points):
    """The light of a wheel that was done already, if this one is the same (its mirror image or turned round, which the sky does not mind)."""
    p, light = known
    if len(p) == len(points):
        tree = cKDTree(p)
        for turn in ((1, 1, 1), (1, 1, -1), (1, -1, 1), (1, -1, -1)):
            far, i = tree.query(points * turn)
            if far.max() < 0.0015:
                return light[i]
    return None


def fits(rule, name, count):
    import re
    path, material = name
    return ("node" not in rule or any(re.search(rule["node"], q) for q in path.split("/"))) and ("material" not in rule or bool(re.search(rule["material"], material))) and ("triangles" not in rule or count == rule["triangles"])


def wheel_parts(key, car, said):
    """New parts of each wheel in the wheel's own frame (outside is +x on the right, -x on the left), and the rule that takes the old tyres away."""
    out, rules, known = {}, [], []
    for w in range(4):
        hub = car.wheels[w]
        s = 1.0 if w % 2 else -1.0
        own = [i for i, (path, _) in enumerate(car.names) if f"/Wheel{w}/" in path + "/"]
        counts = {i: int((car.node == i).sum()) for i in own}
        rows, worn = [], np.zeros(len(car.tri), bool)
        if "tyre" in said:
            old = [i for i in own if fits(said["tyre"], car.names[i], counts[i])]
            if not old:
                raise SystemExit(f"{key}: no tyre on wheel {w} by {said['tyre']}")
            worn = np.isin(car.node, old) & (np.hypot(*(car.tri.mean(1) - hub)[:, 1:].T) > said["tyre"].get("beyond", 0.0))
            grow = np.array((1.0, said.get("grow", 1.0), said.get("grow", 1.0)))
            if "grow" in said:
                within = np.isin(car.node, own) & ~worn
                car.tri[within] = hub + (car.tri[within] - hub) * grow
            q = (car.tri[worn] - hub).reshape(-1, 3) * (s, 1, 1)
            r = np.hypot(q[:, 1], q[:, 2])
            R, half = float(np.quantile(r, 0.999)), float(max(q[r > r.max() * 0.7, 0].max(), -q[r > r.max() * 0.7, 0].min()))
            e = (car.tri[np.isin(car.node, own) & ~worn] - hub).reshape(-1, 3) * (s, 1, 1)
            re_ = np.hypot(e[:, 1], e[:, 2])
            edge = e[:, 0] > 0.3 * half
            rim = float(np.quantile(re_[edge], 0.9995))
            face = float(np.quantile(e[edge & (re_ > rim - 0.004), 0], 0.6))
            inner = e[:, 0] < 0
            back = float(e[inner & (re_ > rim - 0.02), 0].min()) if (inner & (re_ > rim - 0.02)).any() else 0.0
            back = back if back < -0.6 * half else -half + 0.012       # a wheel without a barrel of its own
            if "rim" in said:
                rim, back = said["rim"]["edge"], said["rim"]["back"]
            size = R, half, rim, face, max(back, -half + 0.004)
            rows.append((tyre(*size), "tyre"))
            if w in (1, 3):
                print(f"{key}: wheel {w}: tyre {2000 * R:.0f} mm by {2000 * half:.0f} mm on a rim of {2000 * rim:.0f} mm, edge {1000 * face:.0f} mm out, {1000 * back:.0f} mm in")
        rims, seen = car.flat_parts(w, said.get("tyre")), car.tri[np.isin(car.node, own) & ~worn] @ np.diag((s, 1, 1)) - hub * (s, 1, 1)
        for _, m in rims:
            if "grow" in said:
                m.p, m.n = [q * grow for q in m.p], [unit(q / grow) for q in m.n]
            # A rim modelled inside out (the estate's; its material is drawn from both sides, so it does not show) would get its daylight from the car's side.
            p, n, _, _, t = m.arrays()
            face_x = np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]])[:, 0] * s
            if (n[:, 0] * s).mean() < -0.5:
                m.n = [-q for q in m.n]
            if face_x.sum() < -0.5 * np.abs(face_x).sum():
                m.t = [q[:, ::-1] for q in m.t]
        if "rim" in said:
            silver, dark = rims_made.cast(rim, face, back)
            rows.append((dark, rims_made.BOLTS))
            rims = [(rims_made.SILVER, silver if s > 0 else mirrored(silver))]
            seen = silver.arrays()[0][silver.arrays()[4]]
        if "disc" in said:
            d = said["disc"]
            rows.append((disc(d["x"][w // 2], d["inner"], d["outer"]), "small"))
        if "shield" in said:
            rows.append((shield(**said["shield"]), "small"))
        if said.get("valve"):
            seat = valve_seat(seen, rim, face)
            if seat is not None:
                rows.append((valve().placed(seat), "small"))
                if w in (1, 3):
                    print(f"{key}: wheel {w}: a valve {1000 * math.hypot(seat[1, 3], seat[2, 3]):.0f} mm from the hub, {1000 * (face - seat[0, 3]):.0f} mm behind the rim's edge")
        if s < 0:
            rows = [(mirrored(m), k) for m, k in rows]
        # The rim itself, unchanged but for the daylight it gets between its spokes, kept in the vertex colours (world/paint.py's trim multiplies its paint by them).
        if rims:
            each = [m.arrays() for _, m in rims]
            p, n = np.concatenate([q[0] for q in each]) * (s, 1, 1), np.concatenate([q[1] for q in each]) * (s, 1, 1)
            light = next((k for k in (as_before(q, p) for q in known) if k is not None), None)
            if light is None:
                block = [q[0][q[4]] * (s, 1, 1) for q in each] + ([o[0][o[4]] for o in [tyre(*size, around=24).arrays()]] if "tyre" in said else [])
                light = daylight(np.concatenate(block), p, n)
                known.append((p, light))
            finish = said.get("finish", {})
            for (material, m), part in zip(rims, np.split(light, np.cumsum([len(q[0]) for q in each])[:-1])):
                if material["name"] in finish:
                    base, metal, rough = finish[material["name"]]
                    material = {"name": "Rim_" + material["name"], "pbrMetallicRoughness": {"baseColorFactor": [*base, 1.0], "metallicFactor": metal, "roughnessFactor": rough}}
                m.c = [np.repeat((0.22 + 0.78 * np.clip(part * 1.25, 0, 1))[:, None], 3, 1)]
                rows.append((m, material))
            for name in [said["rim"]["old"]] if "rim" in said else ["^" + m["name"].replace(".", "[.]") + "$" for m, _ in rims]:
                rule = {"wheels": True, "material": name}
                if rule not in rules:
                    rules.append(rule)
        out[w] = rows
    if "tyre" in said:
        rules.append(dict(said["tyre"], wheels=True))
    return out, rules


def netting(mesh, car, rear, box, part, out=0.006, wide=0.120, cut=8):
    """A skin of black mesh `out` before a sheet of the car (part: the rule that picks it), over the box (x0, x1, y0, y1) seen straight on; wide: a patch of the picture on the car."""
    x0, x1, y0, y1 = box
    s = 1.0 if rear else -1.0
    sheet = car.pick(**part)
    around = x0 - 0.01, x1 + 0.01, y0 - 0.01, y1 + 0.01, rear, 0.002
    gx, gy, z = car.skin(*around, sheet)
    paint = car.skin(*around, ~sheet)[2] * s
    dx, dy, there = gx[0, 1] - gx[0, 0], gy[0, 0] - gy[1, 0], np.isfinite(z)
    z = z[tuple(ndi.distance_transform_edt(~there, return_distances=False, return_indices=True))] * s
    lid = ndi.minimum_filter(np.where(np.isfinite(paint) & (np.nan_to_num(paint, nan=-9.0) > z), paint - 0.004, np.inf), 9)
    # Beside a lamp the sheet falls away steeply: the mesh stays before all of it, and under the paint where that begins.
    z = s * np.maximum(np.minimum(ndi.gaussian_filter(ndi.maximum_filter(z, 9), 2.0) + out, lid), z + 0.0015)
    normal = np.stack([-np.gradient(z, axis=1) / dx, np.gradient(z, axis=0) / dy, np.ones_like(z)], -1) * s
    u0, v0, u1, _ = SMALL["mesh"]
    v1, tall = v0 + (u1 - u0) * 3 ** 0.5 / 4, wide * 3 ** 0.5 / 4                # four rows of the comb: one patch runs on into the next
    a, b = np.meshgrid(np.linspace(0, 1, cut + 1), np.linspace(0, 1, cut // 2 + 1))
    k, count = np.arange(a.size).reshape(a.shape), 0
    quads = np.stack([k[:-1, :-1], k[:-1, 1:], k[1:, 1:], k[1:, :-1]], -1).reshape(-1, 4)
    for i in range(math.ceil((x1 - x0) / wide)):
        for j in range(math.ceil((y1 - y0) / tall)):
            x, y = x0 + (i + a) * wide, y0 + (j + b) * tall
            at = np.stack([(gy[0, 0] - y) / dy, (x - gx[0, 0]) / dx])
            good = (ndi.map_coordinates(there.astype(np.float32), at, order=1, cval=0.0) > 0.99).ravel()
            t = quads[good[quads].any(1)]
            if len(t):
                t = np.concatenate([t[:, [0, 1, 2]], t[:, [0, 2, 3]]])
                mesh.add(np.stack([x, y, ndi.map_coordinates(z, at, order=1, mode="nearest")], -1), np.stack([ndi.map_coordinates(normal[..., c], at, order=1, mode="nearest") for c in range(3)], -1),
                         np.stack([u0 + (u1 - u0) * a, v1 + (v0 - v1) * b], -1), t if rear else t[:, ::-1])
                count += len(t)
    return count


def belly(mesh, car, part, cell=0.04):
    """The faces of the underside (part: the rule that picks it) that look down, once more, 3 mm (part's own lift) higher and looking up. It only has to keep the light out: where the model has
    more than 8,000 (the Renault 12: 35,000) their corners are gathered in cells of 4 cm."""
    lift = part.get("lift", 0.003)
    t = car.tri[car.pick(**{k: v for k, v in part.items() if k != "lift"})]
    n = unit(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]))
    t, n = t[n[:, 1] < -0.3], n[n[:, 1] < -0.3]
    if len(t) > 8000:
        p = t.reshape(-1, 3)
        k = np.unique(np.floor(p / cell).astype(int), axis=0, return_inverse=True)[1].ravel()
        middle = np.stack([np.bincount(k, p[:, c]) for c in range(3)], 1) / np.bincount(k)[:, None] * (0.98, 1, 1)    # drawn in: so coarse a sheet came through the wings beside the wheels
        k = k.reshape(-1, 3)
        k = k[(k[:, 0] != k[:, 1]) & (k[:, 1] != k[:, 2]) & (k[:, 2] != k[:, 0])]
        t = middle[k[np.unique(np.sort(k, 1), axis=0, return_index=True)[1]]]
        n = unit(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]))
        t, n = np.where((n[:, 1] > 0)[:, None, None], t[:, ::-1], t), np.where(n[:, 1:2] > 0, -n, n)
    mesh.add(t.reshape(-1, 3) + (0, lift, 0), np.repeat(-n, 3, 0), np.repeat(region("soot", 0.5, 0.6)[None], 3 * len(t), 0), np.arange(3 * len(t)).reshape(-1, 3)[:, ::-1])
    return len(t)


def fins(mesh, key, part):
    """Every piece of a part as it is, but so many metres thick (x) and in the small parts' rubber."""
    car = Car(key)
    t = car.tri[car.pick(node=part["node"], material=part["material"])]
    label = cars_join.pieces(t)
    for one in np.unique(label):
        p = t[label == one].reshape(-1, 3)
        middle = (p[:, 0].min() + p[:, 0].max()) / 2
        p[:, 0] = middle + (p[:, 0] - middle) * part["thick"] / np.ptp(p[:, 0])
        n = unit(np.cross(p[1::3] - p[::3], p[2::3] - p[::3]))
        mesh.add(p, np.repeat(n, 3, 0), region("rubber", 0.1 + 0.8 * (p[:, 2] - p[:, 2].min()) / np.ptp(p[:, 2]), 0.1 + 0.8 * (p[:, 1] - p[:, 1].min()) / np.ptp(p[:, 1])), np.arange(len(p)).reshape(-1, 3))
    return len(np.unique(label))


def bars(key, car, file, said):
    """The pieces of a part (said: node and material) that are wider than wide become a material of their own, name; the rest of the part comes back as it was. Returns the rule that drops the old one."""
    kinds = {True: Mesh(), False: Mesh()}
    look = None
    for i, m in car.worlds.items():
        if not re.search(said["node"], car.doc["nodes"][i].get("name", "")) or "mesh" not in car.doc["nodes"][i]:
            continue
        for p in car.doc["meshes"][car.doc["nodes"][i]["mesh"]]["primitives"]:
            own = car.doc["materials"][p["material"]]
            if not re.search(said["material"], own["name"]):
                continue
            look = own
            q = read_accessor(car.doc, car.blob, p["attributes"]["POSITION"]).astype(float) @ m[:3, :3].T + m[:3, 3]
            n = unit(read_accessor(car.doc, car.blob, p["attributes"]["NORMAL"]).astype(float) @ np.linalg.inv(m[:3, :3]))
            t = read_accessor(car.doc, car.blob, p["indices"]).astype(np.int64).reshape(-1, 3)
            t = t[:, ::-1] if np.linalg.det(m[:3, :3]) < 0 else t
            label = cars_join.pieces(q[t])
            for one in np.unique(label):
                mine = t[label == one]
                used, back = np.unique(mine, return_inverse=True)
                kinds[bool(np.ptp(q[used][:, 0]) > said["wide"])].add(q[used], n[used], np.zeros((len(used), 2)), back.reshape(-1, 3))
    black = file.material(said["name"], None, base=said["base"], metal=0.0, rough=said["rough"])
    file.node("Body_Bars", file.mesh("Body_Bars", [(kinds[True], black), (kinds[False], file.copied(look))]))
    print(f"{key}: {len(kinds[True].t)} bars as {said['name']}, {len(kinds[False].t)} other pieces as they were")
    return {"node": said["node"], "material": said["material"]}


def body_parts(key, car, said):
    mesh = Mesh()
    join = lambda m: mesh.add(*[m.arrays()[i] for i in (0, 1, 2, 4, 3)])
    for at, r, length, finish, axis in said.get("tips", ()):
        join(tip(at, r, length, finish, axis))
    for foot, top, r, finish in said.get("rods", ()):
        join(rod(foot, top, r, finish))
    for x0, x1, y0, y1 in said.get("gaps", ()):
        # A sheet of black mesh a hand's breadth behind an opening.
        _, _, z = car.skin(x0 - 0.03, x1 + 0.03, y0 - 0.02, y1 + 0.02, True)
        back = float(np.nanquantile(z, 0.6)) - 0.050
        a = 0.075                                                      # the patch is this wide on the car
        u0, v0, u1, v1 = SMALL["mesh"]
        nx, ny = max(1, math.ceil((x1 - x0) / a)), max(1, math.ceil((y1 - y0) / (a * (v1 - v0) / (u1 - u0))))
        for i in range(nx):
            for j in range(ny):
                ax, bx = x0 + (x1 - x0) * i / nx, x0 + (x1 - x0) * (i + 1) / nx
                ay, by = y0 + (y1 - y0) * j / ny, y0 + (y1 - y0) * (j + 1) / ny
                mesh.add([(ax, ay, back), (bx, ay, back), (bx, by, back), (ax, by, back)], [(0, 0, 1.0)] * 4, [(u0 + 0.002, v1 - 0.002), (u1 - 0.002, v1 - 0.002), (u1 - 0.002, v0 + 0.002), (u0 + 0.002, v0 + 0.002)], [(0, 1, 2), (0, 2, 3)])
    for x0, x1, y0, y1, z in said.get("closed", ()):
        s = 1.0 if z > 0 else -1.0
        mesh.add([(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)], [(0, 0, s)] * 4, np.repeat(region("soot", 0.5, 0.6)[None], 4, 0), [(0, 1, 2), (0, 2, 3)] if z > 0 else [(0, 2, 1), (0, 3, 2)])
    for rear, box, part in said.get("nets", ()):
        print(f"{key}: black mesh over {part['node']} in {box}: {netting(mesh, car, rear, box, part)} triangles")
    glass = np.array(["/Wheel" in path or material.startswith(("GLP_Glass", "GLP_Lens")) for path, material in car.names])
    for p, n, t in car_gaps.build(key, car.tri[~glass[car.node]]):
        mesh.add(p, n, np.repeat(region("soot", 0.5, 0.6)[None], len(p), 0), t)
    if "arches" in said:
        for p, n, t in car_arches.build(car, *said["arches"]):
            mesh.add(p, n, np.repeat(region("soot", 0.5, 0.6)[None], len(p), 0), t)
    if "fins" in said:
        print(f"{key}: {fins(mesh, key, said['fins'])} fins {1000 * said['fins']['thick']:.0f} mm thick")
    if "belly" in said:
        print(f"{key}: {belly(mesh, car, said['belly'])} faces of the underside once more, looking up")
    for at, reach, part in said.get("throats", ()):
        found = throat(car, at, reach, part)
        if found is None:
            print(f"{key}: no hollow at {at}")
            continue
        rows, size = found
        e1, e2 = np.gradient(rows, axis=0), np.gradient(rows, axis=1)
        normal = unit(np.cross(e2, e1))
        normal = np.where(normal[..., 2:] < 0, -normal, normal)
        uv = np.stack([region("soot", np.linspace(0, 1, rows.shape[1]), np.full(rows.shape[1], v)) for v in (0.05, 0.07, 0.14, 0.30, 0.6, 0.9, 1.0)])
        mesh.strip(rows, normal, uv, closed=False)
        t = mesh.t[-1] - (mesh.count - rows.shape[0] * rows.shape[1])
        p = rows.reshape(-1, 3)[t]
        if np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])[:, 2].sum() < 0:
            mesh.t[-1] = mesh.t[-1][:, ::-1]
        print(f"{key}: a throat {size[0]:.0f} x {size[1]:.0f} mm at {at}")
    return mesh if mesh.count else None


def make(key, folder=OUT):
    f = File()
    drop = []
    if key in plates.CARS:
        mesh, maps, drop = plates.build(key)
        f.node("Body_Plates", f.mesh("Body_Plates", [(mesh, f.material("CarPlate", maps, specular=plates.FILM))]))
    said = CARS.get(key, {})
    drop = drop + [dict(r) for r in said.get("drop", ())]
    car = Car(key, drop)
    for w, off in cars_join.WHEELS.get(key, {}).get("axle", {}).items():
        car.wheels[w] = car.wheels[w] + off
    looks = {}

    def look(name):
        if name not in looks:
            # Rubber, soot and mesh hardly mirror: with a plastic's 0.5 the tyres stood cream white in a low sun (paint.py). On the steel among the small parts the value has no effect.
            looks[name] = f.material("CarSmall", small_maps(), specular=0.08) if name == "small" else f.material("CarTyre", tyre_maps(), specular=0.08)
        return looks[name]
    mesh = body_parts(key, car, said)
    if "window" in said:
        glass, (p, n, t, places) = car_window.build(car, said["window"])
        mesh = mesh or Mesh()
        # The rubber's patch of the sheet covers 12 by 6 centimetres of it and runs to and fro.
        to_and_fro = lambda x: 0.02 + 0.96 * np.abs(np.mod(x, 2.0) - 1.0)
        mesh.add(p, n, region("rubber", to_and_fro(places[:, 0] / 0.12), to_and_fro(places[:, 1] / 0.06)), t)
        pane = Mesh()
        pane.add(glass[0], glass[1], glass[0][:, :2], glass[2])
        f.node("Body_RearWindow", f.mesh("Body_RearWindow", [(pane, f.copied(car_window.GLASS))]))
        drop.append(dict(said["window"]))
    if mesh is not None:
        f.node("Body_Outside", f.mesh("Body_Outside", [(mesh, look("small"))]))
    lamp = lamps.build(key, car, f)
    if lamp is not None:
        f.node("Body_Lamps", f.mesh("Body_Lamps", [lamp[:2]]))
        drop += lamp[2]
    drop += headlamps.build(key, car, f)
    drop += car_trim.script(key, car, f)
    if "bars" in said:
        drop.append(bars(key, car, f, said["bars"]))
    if "tyre" in said or "disc" in said:
        wheels, rules = wheel_parts(key, car, said)
        drop += rules
        for w, rows in wheels.items():
            m = np.eye(4)
            m[:3, 3] = car.wheels[w]
            f.node(f"Wheel{w}_New", f.mesh(f"Wheel{w}_New", [(part, look(kind) if isinstance(kind, str) else f.copied(kind)) for part, kind in rows]), m)
    f.save(os.path.join(folder, f"{key}.glb"))
    json.dump({"drop": drop}, open(os.path.join(folder, f"{key}.json"), "w", encoding="utf-8"), indent=1)
    count = sum(f.doc["accessors"][p["indices"]]["count"] // 3 for m in f.doc["meshes"] for p in m["primitives"])
    print(f"{key}: {count} triangles, {len(f.doc['materials'])} materials, {os.path.getsize(os.path.join(folder, key + '.glb')) / 1e6:.1f} MB")


def main():
    keys, folder = plates.wanted(sorted(set(CARS) | set(plates.CARS)))
    for key in keys:
        make(key, folder)


if __name__ == "__main__":
    main()
