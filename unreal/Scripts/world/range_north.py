"""The range's northern end, 25 to 33 km off: the one part beyond the detailed square that stands above the valley's woods all along the road. As coarse as the rest of the horizon (128 m cells, 32 m
texels) it was a smooth dough beside the sharp Mount Moran.

Usage: python -I range_north.py       after range_colour.py horizon and range_mesh.py canopy, before range_mesh.py mesh; Import/World/Range/range_north.png (8 m a texel, 1024 square) and work/north.npz

Heights and colours are the coarse model's and the satellite's, both 40 m here. What is finer is drawn: gullies that run down the slopes with the ribs between them, snow that keeps its area but lies
in the gullies, level bands in the rock. Right in kind and strength, not in place.
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from range_colour import *
from range_land import BASE, far_sampler

STEP8, MARGIN = 8.0, 512                          # the heights go on for MARGIN metres round the texture's square: the mesh's cells grow coarse there


@nb.njit(parallel=True, fastmath=True)
def down_slope(a, gx, gz, reach, out):
    """Averages a picture along the way water takes, `reach` cells up and down: noise becomes gullies and ribs."""
    n, m = a.shape
    for i in nb.prange(n):
        for j in range(m):
            total, count = a[i, j], 1.0
            for sign in (-1.0, 1.0):
                y, x = float(i), float(j)
                for k in range(reach):
                    p, q = int(y + 0.5), int(x + 0.5)
                    g = math.sqrt(gx[p, q] ** 2 + gz[p, q] ** 2) + 1e-6
                    y, x = y + sign * gz[p, q] / g, x + sign * gx[p, q] / g
                    if y < 0 or x < 0 or y > n - 1.001 or x > m - 1.001:
                        break
                    w = 1.0 - k / reach
                    total += w * a[int(y + 0.5), int(x + 0.5)]
                    count += w
            out[i, j] = total / count
    return out


def heights(x, z):
    """The coarse model at points x by z; along the square's edge the square's own heights."""
    X, Z = np.meshgrid(x, z)
    h = np.empty(X.shape, np.float32)
    to_geo = transformer(4269)
    sample = far_sampler()
    for r in range(0, len(z), 128):
        h[r:r + 128] = sample(*to_geo.transform(*to_map(X[r:r + 128], Z[r:r + 128])))
    # The model's own 40 m steps show as terraces: evened out over one of them.
    h = ndimage.gaussian_filter(h - BASE - ((X - CX) ** 2 + (Z - CZ) ** 2).astype(np.float32) / (2.0 * EARTH), 2.2)
    edge = np.load(os.path.join(WORK, "drawn4.npy"), mmap_mode="r")[-1]
    own = np.interp(x, np.arange(len(edge)) * 4.0 - SQUARE, np.asarray(edge))
    row = int(round((SQUARE - z[0]) / STEP8))
    return h + (own - h[row])[None].astype(np.float32) * smooth(700.0, 0.0, np.abs(Z - SQUARE)).astype(np.float32)


def main():
    t0 = time.time()
    x0, x1, z0, z1 = NORTH
    # Nodes every 8 m, the texels' corners.
    x, z = np.arange(x0 - MARGIN, x1 + MARGIN + 1, STEP8), np.arange(z0 - MARGIN, z1 + MARGIN + 1, STEP8)
    h = heights(x, z)
    smoothed = ndimage.gaussian_filter(h, 5.0)
    gz, gx = np.gradient(smoothed, STEP8)
    steep = np.hypot(gx, gz)
    rng = np.random.default_rng(9724)
    def gullies(width, reach, rng=rng):
        a = down_slope(ndimage.gaussian_filter(rng.standard_normal(h.shape), width).astype(np.float32), gx.astype(np.float32), gz.astype(np.float32), reach, np.empty(h.shape, np.float32))
        return a / a.std()
    broad, fine = gullies(5.0, 70), gullies(1.9, 34)
    # Ribs are sharp and gullies round, or the other way about where snow and water work: a little of the first.
    ribs = lambda a: 0.75 * a - 0.45 * (np.abs(a) - 0.8)
    X, Z = np.meshgrid(x, z)
    inside = smooth(0.0, 500.0, np.minimum(np.minimum(X - x0, x1 - X), z1 - Z)) * smooth(0.0, 250.0, Z - z0)
    strong = smooth(0.18, 0.62, steep) * inside
    h = h + (strong * (10.0 * ribs(broad) + 4.2 * ribs(fine))).astype(np.float32)
    print(f"heights {h.min():.0f} .. {h.max():.0f} m, {time.time() - t0:.0f} s", flush=True)

    # ---- colours at the texels' centres, by the horizon's own rules
    k = MARGIN // int(STEP8)
    n = int(x1 - x0) // int(STEP8)
    xc, zc = x0 + (np.arange(n) + 0.5) * STEP8, z0 + (np.arange(n) + 0.5) * STEP8
    middle = lambda a: (0.25 * (a[:-1, :-1] + a[1:, :-1] + a[:-1, 1:] + a[1:, 1:]))[k:k + n, k:k + n].astype(np.float32)
    e, nn = map_coords(xc, zc, 32612)
    folder, index = folder_index("s2_20220721")
    band = {}
    for b in ("B04", "B03", "B02", "B08", "B11"):
        out, known = np.zeros((n, n), np.float32), np.zeros((n, n), bool)
        for tile in ("WP", "VP", "WN", "VN"):
            m, a = index[f"{b}_far_{tile}"], np.load(os.path.join(folder, f"{b}_far_{tile}.npy")).astype(np.float32)
            r, c = ((m["y0"] - nn) / m["dy"] - 0.5).astype(np.float32), ((e - m["x0"]) / m["dx"] - 0.5).astype(np.float32)
            here = (r > 1) & (c > 1) & (r < a.shape[0] - 2) & (c < a.shape[1] - 2) & ~known
            if here.any():
                t = bicubic(a, r, c, np.empty(out.shape, np.float32))
                out[here] = np.maximum(t[here], 20.0) / 10000.0
                known |= here
        band[b] = out
    hc, gxc, gzc, st = middle(h), middle(gx), middle(gz), middle(steep)
    ndsi = (band["B03"] - band["B11"]) / (band["B03"] + band["B11"] + 1e-3)
    ndvi = (band["B08"] - band["B04"]) / (band["B08"] + band["B04"] + 1e-3)
    visible = (band["B04"] + band["B03"] + band["B02"]) / 3
    snow = smooth(0.10, 0.42, ndsi) * smooth(0.17, 0.40, visible) * (hc > 250)
    plants, wood = smooth(0.25, 0.55, ndvi), smooth(0.45, 0.62, ndvi) * smooth(0.075, 0.050, band["B03"]) * smooth(0.27, 0.20, band["B11"])
    rgb = np.stack([band["B04"], band["B03"], band["B02"]], -1)
    left = light_left(np.log(light(scene_sun(), 1.0, 1.0, gxc, gzc)).astype(np.float32), plants, wood * (1 - snow), st, STEP8)
    rgb = (rgb * np.exp(-0.55 * np.tanh(left / 0.55))[..., None]).astype(np.float32)
    # A 40 m pixel half in snow is snow and rock side by side: the snow keeps its share of the ground and lies in the gullies.
    hollow = middle(broad * -0.6 + fine * -0.8 + 0.5 * rng.standard_normal(h.shape))
    rank = np.searchsorted(np.sort(hollow.ravel()), hollow.ravel()).reshape(hollow.shape) / hollow.size
    mixed = smooth(0.03, 0.25, snow) * smooth(0.99, 0.75, snow)
    lies = smooth(-0.10, 0.10, rank - (1.0 - snow))
    lum = rgb.mean(-1, keepdims=True)
    sharp = np.where(lies[..., None] > 0.5, np.maximum(lum, 0.55), np.minimum(rgb, 0.17 * rgb / np.maximum(lum, 1e-3)))
    rgb = rgb + (mixed[..., None] * (sharp - rgb)).astype(np.float32)
    snow = snow + mixed * (lies - snow)
    rgb, _, _ = colours(rgb.astype(np.float32), snow.astype(np.float32), plants, hc, gxc, gzc, ndvi, np.zeros_like(hc), wood)
    bare = np.clip(1 - plants - snow, 0, 1)
    # The noon sun stands behind the eye here and hardly shows a gully by its slope alone: the shade in it, the scree on the ribs and the dry grass between are painted.
    # Everywhere alike they are pleats in a cloth: from face to face they are deep or hardly there, and wider ones lie among them.
    chance = np.random.default_rng(9725)
    def depth(width):
        a = ndimage.gaussian_filter(chance.standard_normal(h.shape), width)
        return smooth(-0.9, 1.5, a / a.std())
    drawn = middle(strong * (0.42 * depth(40.0) * ribs(broad) + 0.46 * depth(28.0) * ribs(fine) + 0.22 * ribs(gullies(10.0, 110, chance)))) * (1 - 0.75 * snow)
    level = [np.meshgrid(xc, zc)[k].astype(np.float32) for k in (0, 1)]
    leaning = (hc + 0.05 * level[0]).astype(np.float32)
    bands = strata(level[0], leaning, level[1], np.empty(hc.shape, np.float32))
    # Broken rock as range_colour.py's walls have it, in blocks a camera can tell from the valley.
    rough, empty = smooth(0.30, 0.55, st), lambda: np.empty(hc.shape, np.float32)
    shine = lambda fx, fz: np.log(light(SUN.astype(np.float32), 1.0, 1.0, fx, fz, 0.14))
    even = shine(gxc, gzc)
    for salt, (size, high, share, crack) in enumerate(((95.0, 0.8, 0.8, 0.5), (50.0, 0.6, 0.9, 0.55), (27.0, 0.9, 0.9, 0.35))):
        joint = empty()
        a, b = facets(level[0], leaning, level[1], np.ascontiguousarray(gxc), np.ascontiguousarray(gzc), size, high, np.full(hc.shape, 0.34, np.float32), 40 + 11 * salt, empty(), empty(), joint)
        drawn = drawn + rough * (1 - 0.6 * plants) * (1 - 0.7 * snow) * (share * (shine(a, b) - even) - crack * joint)
    speck = ndimage.gaussian_filter(rng.standard_normal(hc.shape), 0.7)
    drawn = drawn + 0.12 * bands * bare * rough + (speck / speck.std()) * (0.34 * plants + 0.10 * bare)
    drawn = np.exp(np.clip(drawn, -1.3, 0.7))
    rgb = rgb * (drawn / ndimage.gaussian_filter(drawn, 12.0))[..., None]
    Image.fromarray((to_srgb(np.clip(rgb, 0.004, 0.86)) * 255 + 0.5).astype(np.uint8)).save(os.path.join(OUT, "range_north.png"), compress_level=6)
    sky = sky_view(h[::2, ::2].astype(np.float32), 16.0, 16, 3000.0)
    np.savez_compressed(os.path.join(WORK, "north.npz"), x=x, z=z, h=h, sky=sky, snow=snow.astype(np.float32), wood=wood.astype(np.float32))
    print(f"range_north.png: snow {100 * snow.mean():.1f} %, wood {100 * wood.mean():.1f} %, {os.path.getsize(os.path.join(OUT, 'range_north.png')) / 1e6:.1f} MB, {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
