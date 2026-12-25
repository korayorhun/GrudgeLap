"""The road's near-field aggregate and the noise all its materials share.
Usage: python road_detail.py
Writes into Import/World/Road:
  T_Road_Grain_Color.png     (linear) RGB the aggregate's albedo over its mean, divided by 3 (0.333 = unchanged); A its height, 0..1
  T_Road_Grain_Surface.png   (linear) R, G the height's slope along the picture's columns and rows, 0.5 +- 0.5; B roughness about 0.5; A occlusion
  T_Road_Noise.png           (linear) four independent tiling noises, mean 0.5, features of an eighth of the tile and finer
The grain is Poly Haven's asphalt_floor (2.35 m, worn asphalt with its stones laid bare), freed of everything wider than a hand, which the sections' own maps bring."""
import os

from road_lib import *

TILE = 2.35


def flat(a, metres_wide, side):
    """What is left of a tiling picture without its features wider than metres_wide."""
    return blur(a, metres_wide / TILE * side, ("wrap", "wrap"))


def main():
    folder = os.path.join(SRC, "asphalt_floor")
    lin = to_linear(read_rgb(os.path.join(folder, "asphalt_floor_diff_4k.jpg")))
    side = lin.shape[0]
    ratio = np.empty_like(lin)
    for i in range(3):
        ratio[..., i] = lin[..., i] / np.maximum(flat(lin[..., i], 0.09, side), 1e-3)
    del lin
    grey = luminance(ratio)[..., None]
    ratio = lerp(grey, ratio, 0.75)                      # the stones' own tints, a little quieter
    ratio /= ratio.mean((0, 1))
    height = read_grey16(os.path.join(folder, "asphalt_floor_disp_4k.png"))
    height = height - flat(height, 0.06, side)
    low, high = np.percentile(height[::4, ::4], (0.5, 99.5))
    height = np.clip((height - low) / (high - low), 0, 1)
    rgb = np.clip(ratio / 3.0, 0, 1)
    print("  grain: deviation of the albedo %.2f, height mean %.2f deviation %.2f" % (luminance(ratio).std(), height.mean(), height.std()))
    save(os.path.join(OUT, "T_Road_Grain_Color.png"), np.rint(np.dstack([rgb, height]) * 255).astype(np.uint8))
    del ratio, rgb
    n = read_rgb(os.path.join(folder, "asphalt_floor_nor_gl_4k.jpg")).astype(np.float32) / 127.5 - 1.0
    z = np.maximum(n[..., 2], 0.25)
    sx, sy = -n[..., 0] / z, n[..., 1] / z               # OpenGL's green points up the picture, the rows run down
    sx, sy = sx - float(sx.mean()), sy - float(sy.mean())
    print("  grain: slopes' deviation %.3f %.3f" % (sx.std(), sy.std()))
    rough = read_rgb(os.path.join(folder, "asphalt_floor_rough_4k.jpg"))[..., 0].astype(np.float32) / 255.0
    rough = np.clip(0.5 + rough - flat(rough, 0.09, side), 0, 1)
    ao = read_rgb(os.path.join(folder, "asphalt_floor_ao_4k.jpg"))[..., 0].astype(np.float32) / 255.0
    ao = np.clip(ao / np.percentile(ao[::4, ::4], 90), 0, 1)
    save(os.path.join(OUT, "T_Road_Grain_Surface.png"), np.rint(np.clip(np.dstack([0.5 + 0.5 * sx, 0.5 + 0.5 * sy, rough, ao]), 0, 1) * 255).astype(np.uint8))
    rng = np.random.default_rng(1989)
    layers = [np.clip(0.5 + 0.17 * fbm(rng, (512, 512), 64, 5, 0.5, (True, True)), 0, 1) for _ in range(4)]
    save(os.path.join(OUT, "T_Road_Noise.png"), np.rint(np.dstack(layers) * 255).astype(np.uint8))


if __name__ == "__main__":
    main()
