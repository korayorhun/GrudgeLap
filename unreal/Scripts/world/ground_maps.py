"""The plan as textures for the ground's and the plants' materials, and the ground's scans packed for its layers.

Usage: python ground_maps.py <Import/World/Plan> <Import/PolyHaven> <Import/World/Ground>

plan_a.png  (linear) R wet, G sagebrush, B bare soil, A shade and litter under trees
plan_b.png  (linear) R ploughed, G crop or hay stubble, B wheel ruts and yards (gravel), A the creek's wet margin
plan_c.png  (linear) G metres from the asphalt of a road with a shoulder, over 6: the shaders thin the shoulder's cinder out by it; R, B nothing
plan_far.png (sRGB)  what the ground and its plants look like together from afar, alpha: the share the plants cover
plan_outer.png (sRGB) the same for the hills round the plan, over the whole ground (6144 m), alpha: woods
noise.png (linear)   four independent tiling noises, features of an eighth of the tile and finer, mean 0.5
layer_<n>_colour.png (sRGB colour, alpha = height) and layer_<n>_surface.png (normal x, y, roughness, occlusion), one pair per LAYER, all 2048 square
"""
import json
import os
import site
import sys

sys.path.append(site.getusersitepackages())
import numpy as np
from PIL import Image
from scipy import ndimage
from scipy.spatial import cKDTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from plan import noise, smooth

# Scan, wanted mean linear albedo (the scan is scaled to it), contrast kept. Order is the material's layer number.
LAYERS = [
    ("grass_ground", (0.105, 0.094, 0.048)),        # 0 meadow soil with short grass
    ("grass_path_3", (0.150, 0.127, 0.082)),        # 1 the gravel bench under the sagebrush
    ("park_dirt", (0.105, 0.074, 0.036)),           # 2 litter under trees
    ("brown_mud_dry", (0.098, 0.064, 0.036)),       # 3 ploughed earth
    ("gravel_ground_01", (0.205, 0.172, 0.118)),    # 4 farm tracks and yards
]


def save(path, layers):
    Image.fromarray((np.clip(np.stack(layers, -1), 0, 1) * 255.0 + 0.5).astype(np.uint8)).save(path, compress_level=4)


def to_srgb(x):
    x = np.clip(x, 0, 1)
    return np.where(x <= 0.0031308, x * 12.92, 1.055 * x ** (1 / 2.4) - 0.055)


def to_linear(x):
    return np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4)


def on_the_ground(data, shape):
    """Metres from the asphalt's nearest edge on the plan's grid, only of the road that has a shoulder: where it climbs onto the drawbridge or round the loop, or crosses a hollow on
    an overpass, nothing falls off its side onto the soil below. (The plan's own layer counts every piece of the track, however high it hangs.)"""
    frames = json.load(open(os.path.join(data, "world.json")))["frames"]
    track = np.fromfile(os.path.join(data, "frames.f32"), np.float32).reshape(-1, len(frames["columns"]))
    col = {name: track[:, i] for i, name in enumerate(frames["columns"])}
    half = (shape[0] - 1) / 2
    ground = np.load(os.path.join(data, "..", "Terrain", "heights.npz"))["drawn"]
    above = col["y"] - ndimage.map_coordinates(ground, [half - col["z"], half + col["x"]], order=1, mode="nearest")
    hung = np.isin(col["kind"].astype(int), [frames["kind"].index(k) for k in ("Loop", "RampUp", "Gap", "RampDown")]) | (above > 0.7)
    reach = np.full(shape, 400.0, np.float32)
    x, z = np.meshgrid(np.arange(shape[1]) - half, np.arange(shape[0]) - half)
    distance, index = cKDTree(np.stack([col["x"], -col["z"]], 1)[~hung]).query(np.stack([x.ravel(), z.ravel()], 1), distance_upper_bound=20.0, workers=4)
    hit = np.isfinite(distance)
    reach.ravel()[hit] = distance[hit] - col["halfWidth"][~hung][index[hit]]
    return reach


def tilled(data, size, rng):
    """What sets one part of a field off from another, seen from afar: (shifts of the borders in metres, share of the light along the rows, damp and weedy patches 0..1), over the plan.
    The rows themselves stand up to 330 m from the road only (place.py), and these run the same way."""
    step = 2201.0 / size
    c = (np.arange(size) + 0.5) * step - 1100.5
    along, wide = noise((1024, 1024), 24, rng, 3), noise((1024, 1024), 60, rng, 2)      # read stretched: features of 24 and 60 cells
    rows = np.zeros((size, size), np.float32)
    for f in (q for q in json.load(open(os.path.join(data, "world.json")))["props"] if q["kind"] == "Field"):
        turn, reach = np.radians(f["yaw"]), 0.5 * np.hypot(f["size"][0], f["size"][2]) + 6.0
        cols, lines = (np.flatnonzero(np.abs(c - m) < reach) for m in (f["position"][0], -f["position"][2]))
        dx, dz = np.meshgrid(c[cols] - f["position"][0], c[lines] + f["position"][2])
        u, v = dx * np.cos(turn) + dz * np.sin(turn), -dx * np.sin(turn) + dz * np.cos(turn)
        start = rng.uniform(0, 1024, 2)
        # Bands of 3 m and of a machine's width, which lose and find themselves over 60 to 150 m of row.
        streak = 0.62 * ndimage.map_coordinates(along, [v * 24 / 3.0 + start[0], u * 24 / 60.0 + start[1]], order=1, mode="grid-wrap") + 0.55 * ndimage.map_coordinates(wide, [v * 60 / 10.0 + start[1], u * 60 / 150.0 + start[0]], order=1, mode="grid-wrap")
        inside = (np.abs(u) < f["size"][0] / 2 + 4.0) & (np.abs(v) < f["size"][2] / 2 + 4.0)
        rows[np.ix_(lines, cols)] = np.where(inside, streak, rows[np.ix_(lines, cols)])
    shift = [1.5 * noise((size, size), 13.0 / step, rng, 3) for _ in range(2)]
    patches = 0.85 * noise((size, size), 62.0 / step, rng, 2) + 0.40 * noise((size, size), 24.0 / step, rng, 3) + 0.25 * rows      # hollows of 10 to 30 m, drawn out along the rows
    return shift, 1.0 + np.clip(0.16 * rows, -0.27, 0.27), smooth(-0.1, 1.7, patches)


def main():
    plan_folder, scans, out = sys.argv[1:4]
    os.makedirs(out, exist_ok=True)
    p = np.load(os.path.join(plan_folder, "plan.npz"))
    data = os.path.join(plan_folder, "..", "Data")

    def fit(layer):
        return np.asarray(Image.fromarray(layer.astype(np.float32)).resize((2048, 2048), Image.BILINEAR))

    wet, sage, bare, shade = fit(p["wet"]), fit(p["sage"]), fit(p["bare"]), fit(p["shade"] * (1.0 - p["felled"]))
    creek = fit(p["creek"])
    margin = 1.0 - smooth(1.5, 5.5, creek)
    save(os.path.join(out, "plan_a.png"), [wet, sage, bare, shade])
    save(os.path.join(out, "plan_b.png"), [fit(p["plough"]), np.maximum(fit(p["crop"]), fit(p["hay"])), np.maximum(fit(p["track"]), smooth(0.35, 0.9, fit(p["yard"]))), margin])

    beside = np.clip(fit(np.minimum(np.maximum(np.maximum(p["road"], on_the_ground(data, p["road"].shape)), 0.0), 12.0)) / 6.0, 0.0, 1.0)      # held at 12 first, or a mean with the 400 of the places without a road tells of none
    save(os.path.join(out, "plan_c.png"), [beside * 0.0, beside, beside * 0.0])

    rng = np.random.default_rng(5)
    n1, n2 = noise(wet.shape, 22, rng, 4), noise(wet.shape, 7, rng, 3)

    def paint(colour):
        return np.array(colour, np.float32)

    dry, lush, brush = paint((0.185, 0.158, 0.078)), paint((0.078, 0.108, 0.034)), paint((0.138, 0.146, 0.098))
    w = smooth(0.25, 0.78, wet + 0.05 * n1 + 0.03 * n2)[..., None]
    far = dry + (lush - dry) * w
    s = np.clip(sage * (0.75 + 0.18 * n2), 0, 1)[..., None]
    far = far + (brush - far) * 0.8 * s
    # A field is not one colour between ruled lines: its rows catch the light in streaks, it has damp hollows, weeds and thin places, and its border frays into the grass.
    shift, streaks, patches = tilled(data, wet.shape[0], np.random.default_rng(12))
    lines, cols = np.mgrid[0:wet.shape[0], 0:wet.shape[1]].astype(np.float32)
    frayed = [lines + shift[0] * 2048 / 2201.0, cols + shift[1] * 2048 / 2201.0]
    for name, colour, patch in (("hay", (0.19, 0.17, 0.075), (0.128, 0.138, 0.052)), ("plough", (0.098, 0.064, 0.036), (0.058, 0.047, 0.026)), ("crop", (0.080, 0.112, 0.036), (0.058, 0.076, 0.026))):
        own = paint(colour) + (paint(patch) - paint(colour)) * patches[..., None]
        far = far + (own * streaks[..., None] - far) * ndimage.map_coordinates(fit(p[name]), frayed, order=1, mode="nearest")[..., None]
    for name, colour, share in (("balsamroot", (0.42, 0.30, 0.03), 0.16), ("lupine", (0.12, 0.10, 0.26), 0.20), ("geranium_yarrow", (0.30, 0.24, 0.30), 0.10), ("paintbrush_buckwheat", (0.32, 0.12, 0.06), 0.10)):
        far = far + (paint(colour) - far) * (share * fit(p[name]))[..., None]
    far = far + (paint((0.17, 0.142, 0.096)) - far) * np.clip(bare, 0, 1)[..., None]
    far = far * (1.0 + 0.10 * n1 + 0.07 * n2)[..., None] * (1.0 - 0.35 * np.clip(shade, 0, 1))[..., None]
    cover = np.clip(1.0 - np.maximum(bare, fit(p["plough"])), 0, 1)
    rgb = to_srgb(far)
    save(os.path.join(out, "plan_far.png"), [rgb[..., 0], rgb[..., 1], rgb[..., 2], cover])

    # The hills: dry grass and brush in the clearings, the woods' dark floor under the trees.
    wood, patch, fine, opened, moist = (np.asarray(Image.fromarray(p["outer_" + k]).resize((1024, 1024), Image.BILINEAR)) for k in ("wood", "patch", "fine", "open", "moist"))
    hills = paint((0.150, 0.140, 0.074)) + (lush - paint((0.150, 0.140, 0.074))) * smooth(-0.6, 1.4, 0.7 * fine - 0.4 * patch)[..., None]
    hills = hills + (brush - hills) * (0.6 * smooth(-0.2, 1.2, patch - 0.5 * fine))[..., None]
    # Towards the mountains the sagebrush flats, which take on the colour the photographed land has beyond this ground's edge (range_colour.py): grey and tan, for no farmer waters them.
    c = (np.arange(1024) + 0.5) * 6.0 - 3072.0
    away = np.hypot(*np.meshgrid(c, c))
    flats = paint((0.112, 0.107, 0.069)) * (1.0 + 0.11 * patch + 0.05 * fine)[..., None]
    hills = hills + (flats - hills) * (opened * smooth(1050.0, 1900.0, away))[..., None]
    hills = hills + (lush - hills) * (0.8 * moist)[..., None]
    hills = hills + (paint((0.038, 0.046, 0.020)) - hills) * (0.85 * np.clip(wood, 0, 1))[..., None]
    rgb = to_srgb(hills * (1.0 + 0.09 * fine)[..., None])
    save(os.path.join(out, "plan_outer.png"), [rgb[..., 0], rgb[..., 1], rgb[..., 2], wood])

    save(os.path.join(out, "noise.png"), [0.5 + 0.17 * noise((512, 512), 64, rng, 5) for _ in range(4)])

    for i, (name, mean) in enumerate(LAYERS):
        folder = os.path.join(scans, "textures", name)

        def load(kind, mode):
            path = next(os.path.join(folder, f) for f in os.listdir(folder) if f"_{kind}_" in f)
            return np.asarray(Image.open(path).convert(mode).resize((2048, 2048), Image.LANCZOS), np.float32) / 255.0

        colour = to_linear(load("diff", "RGB"))
        colour = colour * (np.array(mean, np.float32) / colour.mean((0, 1)))
        height = load("disp", "L")
        low, high = np.percentile(height, (1, 99))
        colour = to_srgb(colour)
        save(os.path.join(out, f"layer_{i}_colour.png"), [colour[..., 0], colour[..., 1], colour[..., 2], (height - low) / max(high - low, 1e-3)])
        normal = load("nor_gl", "RGB")
        # A scan's own tilt is taken out: the gravel's leaned to one corner by some thirty degrees, so that level ground took three times its share of the sun from one side and
        # almost none from the other: cream wedges beside the road at dusk, a black strip at sunrise.
        normal[..., :2] += 0.5 - normal[..., :2].mean((0, 1))
        # OpenGL normals to Unreal's (green points down the picture).
        save(os.path.join(out, f"layer_{i}_surface.png"), [normal[..., 0], 1.0 - normal[..., 1], load("rough", "L"), load("ao", "L")])
    print("ground maps:", ", ".join(sorted(os.listdir(out))))


if __name__ == "__main__":
    main()
