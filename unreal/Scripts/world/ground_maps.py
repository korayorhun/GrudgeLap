"""The plan as textures for the ground's and the plants' materials, and the ground's scans packed for its layers.

Usage: python ground_maps.py <Import/World/Plan> <Import/PolyHaven> <Import/World/Ground>

plan_a.png  (linear) R wet, G sagebrush, B bare soil, A shade and litter under trees
plan_b.png  (linear) R ploughed, G crop or hay stubble, B wheel ruts and yards (gravel), A the creek's wet margin
plan_c.png  (linear) R what the road's shoulder has thrown over the soil beside it: 1 at the strip's edge, gone three metres out
plan_far.png (sRGB)  what the ground and its plants look like together from afar, alpha: the share the plants cover
plan_outer.png (sRGB) the same for the hills round the plan, over the whole ground (6144 m), alpha: woods
noise.png (linear)   four independent tiling noises, features of an eighth of the tile and finer, mean 0.5
layer_<n>_colour.png (sRGB colour, alpha = height) and layer_<n>_surface.png (normal x, y, roughness, occlusion), one pair per LAYER, all 2048 square
"""
import os
import site
import sys

sys.path.append(site.getusersitepackages())
import numpy as np
from PIL import Image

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


def main():
    plan_folder, scans, out = sys.argv[1:4]
    os.makedirs(out, exist_ok=True)
    p = np.load(os.path.join(plan_folder, "plan.npz"))

    def fit(layer):
        return np.asarray(Image.fromarray(layer.astype(np.float32)).resize((2048, 2048), Image.BILINEAR))

    wet, sage, bare, shade = (fit(p[k]) for k in ("wet", "sage", "bare", "shade"))
    creek = fit(p["creek"])
    margin = 1.0 - smooth(1.5, 5.5, creek)
    save(os.path.join(out, "plan_a.png"), [wet, sage, bare, shade])
    save(os.path.join(out, "plan_b.png"), [fit(p["plough"]), np.maximum(fit(p["crop"]), fit(p["hay"])), np.maximum(fit(p["track"]), smooth(0.35, 0.9, fit(p["yard"]))), margin])

    spill = smooth(5.6, 2.5, fit(np.maximum(p["road"], 0.0)))
    save(os.path.join(out, "plan_c.png"), [spill, spill * 0.0, spill * 0.0])

    rng = np.random.default_rng(5)
    n1, n2 = noise(wet.shape, 22, rng, 4), noise(wet.shape, 7, rng, 3)

    def paint(colour):
        return np.array(colour, np.float32)

    dry, lush, brush = paint((0.185, 0.158, 0.078)), paint((0.078, 0.108, 0.034)), paint((0.138, 0.146, 0.098))
    w = smooth(0.25, 0.78, wet + 0.05 * n1 + 0.03 * n2)[..., None]
    far = dry + (lush - dry) * w
    s = np.clip(sage * (0.75 + 0.18 * n2), 0, 1)[..., None]
    far = far + (brush - far) * 0.8 * s
    for name, colour in (("hay", (0.19, 0.17, 0.075)), ("plough", (0.098, 0.064, 0.036)), ("crop", (0.072, 0.115, 0.034))):
        far = far + (paint(colour) - far) * fit(p[name])[..., None]
    for name, colour, share in (("balsamroot", (0.42, 0.30, 0.03), 0.16), ("lupine", (0.12, 0.10, 0.26), 0.20), ("geranium_yarrow", (0.30, 0.24, 0.30), 0.10), ("paintbrush_buckwheat", (0.32, 0.12, 0.06), 0.10)):
        far = far + (paint(colour) - far) * (share * fit(p[name]))[..., None]
    far = far + (paint((0.17, 0.142, 0.096)) - far) * np.clip(bare, 0, 1)[..., None]
    far = far * (1.0 + 0.10 * n1 + 0.07 * n2)[..., None] * (1.0 - 0.35 * np.clip(shade, 0, 1))[..., None]
    cover = np.clip(1.0 - np.maximum(bare, fit(p["plough"])), 0, 1)
    rgb = to_srgb(far)
    save(os.path.join(out, "plan_far.png"), [rgb[..., 0], rgb[..., 1], rgb[..., 2], cover])

    # The hills: dry grass and brush in the clearings, the woods' dark floor under the trees.
    up, wood, patch, fine = (np.asarray(Image.fromarray(p["outer_" + k]).resize((1024, 1024), Image.BILINEAR)) for k in ("up", "wood", "patch", "fine"))
    hills = paint((0.150, 0.140, 0.074)) + (lush - paint((0.150, 0.140, 0.074))) * smooth(-0.6, 1.4, 0.7 * fine - 0.4 * patch)[..., None]
    hills = hills + (brush - hills) * (0.6 * smooth(-0.2, 1.2, patch - 0.5 * fine))[..., None]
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
