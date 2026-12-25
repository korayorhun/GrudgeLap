"""The far land's heights in the game's frame, from the lidar's 4 m overviews: real everywhere, true scale, joined to the rim of the game's own ground.

Usage: python -I range_land.py        reads _src/dem_lidar, dem_cliffs and dem_far (range_fetch.py) and Import/World/Terrain/ground.glb; writes to the work folder

rim.npz       the ground's own border: its height along the four sides, every 16 m
real4.npy     metres above the valley floor at the circuit, float32 nodes every 4 m over +-24576 m (rows = z, columns = x, the game's metres), the Earth's
              curvature taken off, nothing blended: the land as it is, for light, shade and colour
land4.npy     the same with the rim's blend: what is drawn
far.npz       the coarse land beyond the square: 128 m nodes over +-65536 m
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from range_lib import *
from scipy import ndimage

BASE = 2018.8826                                 # metres above the sea: the median within 2.5 km (make-terrain.py, game/assets/terrain/jackson.bin)
SIDE = 24576                                     # half the side of the detailed square: 192 cells of 128 m either way
STEP = 4
N = 2 * SIDE // STEP + 1
BLEND = 900.0


def rim_heights():
    """The drawn ground's border, read from its mesh: {side: heights at -3072..3072 step 16}."""
    import struct
    folder = os.path.join(WORLD, "Terrain")
    with open(os.path.join(folder, "ground.glb"), "rb") as f:
        head = f.read(20)
        size = struct.unpack_from("<I", head, 12)[0]
        doc = json.loads(f.read(size))
        f.read(8)
        start = f.tell()
        centres = {t["name"]: np.array(t["centre"]) for t in json.load(open(os.path.join(folder, "ground.json")))["tiles"]}
        found = []
        for mesh in doc["meshes"]:
            centre = centres[mesh["name"]]
            if np.abs(centre[[0, 2]]).max() < GROUND_HALF - 800:
                continue
            a = doc["accessors"][mesh["primitives"][0]["attributes"]["POSITION"]]
            v = doc["bufferViews"][a["bufferView"]]
            f.seek(start + v["byteOffset"])
            p = np.frombuffer(f.read(v["byteLength"]), np.float32).reshape(-1, 3) + centre
            found.append(p[np.abs(p[:, [0, 2]]).max(1) > GROUND_HALF - 0.01])
    p = np.concatenate(found)
    along = np.arange(-3072, 3073, 16)
    rim = {}
    for name, axis, sign, other in (("west", 0, -1, 2), ("east", 0, 1, 2), ("north", 2, -1, 0), ("south", 2, 1, 0)):
        q = p[np.abs(p[:, axis] - sign * GROUND_HALF) < 0.01]
        heights = np.full(len(along), -1e9)
        index = np.round((q[:, other] + 3072) / 16).astype(int)
        whole = np.abs(q[:, other] - along[index]) < 0.01
        np.maximum.at(heights, index[whole], q[whole, 1])           # the skirt hangs under the border: the upper one counts
        assert heights.min() > -1e8, name
        rim[name] = heights
    return along, rim


def lidar_sampler(source="dem_lidar"):
    folder = os.path.join(SRC, source)
    index = json.load(open(os.path.join(folder, "index.json")))
    names = [n for n in sorted(index, key=lambda n: (not n.startswith("np"), n)) if not index[n].get("missing")]
    arrays = {n: np.load(os.path.join(folder, n + ".npy"), mmap_mode="r") for n in names}

    def sample(x, y):
        """Heights at UTM points; the park's lidar first, the county's where it has none."""
        out = np.full(x.shape, np.nan, np.float32)
        for n in names:
            m, a = index[n], arrays[n]
            c, r = (x - m["x0"]) / m["dx"] - 0.5, (m["y0"] - y) / m["dy"] - 0.5
            # The tiles overlap by six metres, so a tile's outermost half cell may be left to its neighbour.
            want = np.isnan(out) & (c >= -0.75) & (r >= -0.75) & (c <= a.shape[1] - 0.25) & (r <= a.shape[0] - 0.25)
            if not want.any():
                continue
            cw, rw = np.clip(c[want], 0, a.shape[1] - 1.001), np.clip(r[want], 0, a.shape[0] - 1.001)
            c0, r0 = int(cw.min()), int(rw.min())
            piece = np.asarray(a[r0:int(rw.max()) + 2, c0:int(cw.max()) + 2])
            if not np.isfinite(piece).any():
                continue
            i, j = (rw - r0).astype(np.int32), (cw - c0).astype(np.int32)
            fr, fc = (rw - r0 - i).astype(np.float32), (cw - c0 - j).astype(np.float32)
            i1, j1 = np.minimum(i + 1, piece.shape[0] - 1), np.minimum(j + 1, piece.shape[1] - 1)
            out[want] = (piece[i, j] * (1 - fc) + piece[i, j1] * fc) * (1 - fr) + (piece[i1, j] * (1 - fc) + piece[i1, j1] * fc) * fr
        return out

    return sample


def far_sampler():
    folder = os.path.join(SRC, "dem_far")
    index = json.load(open(os.path.join(folder, "index.json")))
    arrays = {n: np.load(os.path.join(folder, n + ".npy")) for n in index}

    def sample(lon, lat):
        out = np.full(lon.shape, np.nan, np.float32)
        for n, a in arrays.items():
            m = index[n]
            c, r = (lon - m["x0"]) / m["dx"] - 0.5, (m["y0"] - lat) / m["dy"] - 0.5
            want = np.isnan(out) & (c >= -0.6) & (r >= -0.6) & (c <= a.shape[1] - 0.4) & (r <= a.shape[0] - 0.4)
            if want.any():
                out[want] = ndimage.map_coordinates(a, [np.clip(r[want], 0, a.shape[0] - 1), np.clip(c[want], 0, a.shape[1] - 1)], order=1, mode="nearest")
        return out

    return sample


def outside(x, z):
    """Metres from the game's own ground, 0 inside it, and the nearest point of it."""
    nx, nz = np.clip(x, -GROUND_HALF, GROUND_HALF), np.clip(z, -GROUND_HALF, GROUND_HALF)
    return np.hypot(x - nx, z - nz), nx, nz


def rim_at(nx, nz, along, rim):
    """The border's height at points of the square's edge (undefined well inside it)."""
    h = np.where(np.abs(nx - GROUND_HALF) < 0.01, np.interp(nz, along, rim["east"]), 0.0)
    h = np.where(np.abs(nx + GROUND_HALF) < 0.01, np.interp(nz, along, rim["west"]), h)
    h = np.where(np.abs(nz + GROUND_HALF) < 0.01, np.interp(nx, along, rim["north"]), h)
    return np.where(np.abs(nz - GROUND_HALF) < 0.01, np.interp(nx, along, rim["south"]), h)


def main():
    t0 = time.time()
    os.makedirs(WORK, exist_ok=True)
    along, rim = rim_heights()
    np.savez(os.path.join(WORK, "rim.npz"), along=along, **rim)
    print("the ground's rim:", {k: (round(float(v.min()), 1), round(float(v.max()), 1)) for k, v in rim.items()}, flush=True)
    to_utm, to_geo = transformer(26912), transformer(4269)
    cliffs, lidar, coarse = lidar_sampler("dem_cliffs"), lidar_sampler(), far_sampler()

    # ---- the detailed square, in blocks of a kilometre or two; a block's map coordinates are bilinear between its corners (off by centimetres)
    real = np.lib.format.open_memmap(os.path.join(WORK, "real4.npy"), "w+", np.float32, (N, N))
    land = np.lib.format.open_memmap(os.path.join(WORK, "land4.npy"), "w+", np.float32, (N, N))
    block, holes = 512, 0
    axis = np.arange(N) * float(STEP) - SIDE
    for r0 in range(0, N, block):
        z = axis[r0:r0 + block]
        for c0 in range(0, N, block):
            x = axis[c0:c0 + block]
            u, v = (x - x[0]) / max(x[-1] - x[0], 1), (z - z[0]) / max(z[-1] - z[0], 1)
            corner = to_utm.transform(*to_map(np.array([x[0], x[-1], x[0], x[-1]]), np.array([z[0], z[0], z[-1], z[-1]])))
            e, n = ((q[0] * (1 - u) + q[1] * u)[None] * (1 - v)[:, None] + (q[2] * (1 - u) + q[3] * u)[None] * v[:, None] for q in corner)
            h = cliffs(e, n)                                # the faces from the 2 m data: its ledges are the sharper
            hole = np.isnan(h)
            if hole.any():
                h[hole] = lidar(e[hole], n[hole])
                hole = np.isnan(h)
            if hole.any():
                holes += int(hole.sum())
                X, Z = np.meshgrid(x, z)
                h[hole] = coarse(*to_geo.transform(*to_map(X[hole], Z[hole])))
            rr = (x[None] - CX) ** 2 + (z[:, None] - CZ) ** 2
            h = h - BASE - rr / (2.0 * EARTH)
            real[r0:r0 + block, c0:c0 + block] = h
            d, nx, nz = outside(x[None], z[:, None])
            if d.min() < BLEND:
                w = smooth(0.0, BLEND, d)
                h = h * w + rim_at(np.broadcast_to(nx, h.shape), np.broadcast_to(nz, h.shape), along, rim) * (1 - w)
            land[r0:r0 + block, c0:c0 + block] = h
        print(f"  rows {min(r0 + block, N)}/{N}, {time.time() - t0:.0f} s", flush=True)
    print(f"detailed land: {np.nanmin(real):.0f} .. {np.nanmax(real):.0f} m, {holes} nodes from the coarse model, {int(np.isnan(real).sum())} unknown")
    real.flush(), land.flush()

    # ---- beyond the square
    a = np.arange(-65536, 65537, 128).astype(float)
    X, Z = np.meshgrid(a, a)
    h = coarse(*to_geo.transform(*to_map(X, Z)))
    print(f"far land: {100 * np.isnan(h).mean():.1f} % unknown")
    np.savez_compressed(os.path.join(WORK, "far.npz"), axis=a, height=(h - BASE - ((X - CX) ** 2 + (Z - CZ) ** 2) / (2.0 * EARTH)).astype(np.float32))
    print(f"done, {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
