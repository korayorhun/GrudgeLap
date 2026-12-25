"""Fetches the open data of the far land, only the windows that are needed, each source into its own folder of _src (about 1.9 GB in all).

Usage: python -I range_fetch.py <what> [...]      what: lidar, cliffs, far, sentinel, naip

lidar     USGS 3D Elevation Program, 1 metre models (projects WY_GrandTetonNP_D22, the rest from WY_North_Converse_2020_D20), their 4 m overviews. Public domain.
cliffs    three of the same tiles at 2 m, for the ledges and ribs of the range's faces.
far       the same programme's 1/3 arc-second seamless tiles, their 1/2700 degree overviews (about 40 m), for the land beyond 24 km. Public domain.
sentinel  Copernicus Sentinel-2 L2A surface reflectance, 21 July 2022: B02 B03 B04 B08 at 10 m, B11 and SCL at 20 m. Free and open.
naip      USDA National Agriculture Imagery Program, July 2022 (19 July nearly everywhere), red green blue near-infrared, the 2.4 m overview where the near
          texture lies and the 4.8 m one of all. Public domain.
Every array is saved as <name>.npy beside an entry in index.json: x0, y0 (the top-left corner), dx, dy, epsg.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from range_lib import *

DEM = "https://prd-tnm.s3.amazonaws.com/StagedProducts/Elevation"
SCENE = "S2A_12TWP_20220721_0_L2A"
S2 = f"https://sentinel-cogs.s3.us-west-2.amazonaws.com/sentinel-s2-l2a-cogs/12/T/WP/2022/7/{SCENE}/"
REACH = HALF + 700.0                              # the window's half side: the square, its margin and the plane's turn against the map


class Store:
    """A folder of arrays and their places; what is there already is not fetched again."""

    def __init__(self, name):
        self.folder = os.path.join(SRC, name)
        os.makedirs(self.folder, exist_ok=True)
        self.path = os.path.join(self.folder, "index.json")
        self.index = json.load(open(self.path)) if os.path.exists(self.path) else {}

    def has(self, name):
        return name in self.index

    def add(self, name, array, x0, y0, dx, dy, epsg, **more):
        if array is not None:
            np.save(os.path.join(self.folder, name + ".npy"), array)
        self.index[name] = {"x0": x0, "y0": y0, "dx": dx, "dy": dy, "epsg": epsg, "shape": None if array is None else list(array.shape), **more}
        json.dump(self.index, open(self.path, "w"), indent=1)


def window(epsg):
    """The square's box in a map's coordinates."""
    side = np.linspace(-REACH, REACH, 9)
    e, n = np.meshgrid(side, side)
    x, y = transformer(epsg).transform(e.ravel(), n.ravel())
    return x.min(), x.max(), y.min(), y.max()


def lidar():
    store = Store("dem_lidar")
    box = window(26912)
    for project, code in (("WY_GrandTetonNP_D22", "np"), ("WY_North_Converse_2020_D20", "nc")):
        for x in range(int(box[0] // 10000), int(box[1] // 10000) + 1):
            for y in range(int(box[2] // 10000) + 1, int(box[3] // 10000) + 2):
                name = f"{code}_x{x}y{y}"
                if store.has(name):
                    continue
                try:
                    c = Cog(f"{DEM}/1m/Projects/{project}/TIFF/USGS_1M_12_x{x}y{y}_{project}.tif", 2)
                except Exception as e:
                    if "404" not in str(e) and "403" not in str(e):
                        raise
                    store.add(name, None, 0, 0, 0, 0, 26912, missing=True)
                    print(name, "is not in the project", flush=True)
                    continue
                a, x0, y0 = c.box(*box)
                a = a[..., 0]
                a[a < -1000] = np.nan
                store.add(name, a, x0, y0, c.dx, c.dy, 26912)
                print(name, a.shape, f"{100 * np.isfinite(a).mean():.0f} % known, {c.remote.read_bytes / 1e6:.0f} MB", flush=True)


def cliffs():
    """The range's faces at 2 m: three tiles of the park's lidar, the county's where it has none."""
    store = Store("dem_cliffs")
    box = window(26912)
    for project, code in (("WY_GrandTetonNP_D22", "np"), ("WY_North_Converse_2020_D20", "nc")):
        for y in (484, 485, 486):
            name = f"{code}_x51y{y}"
            if store.has(name) or (code == "nc" and y == 486):
                continue
            c = Cog(f"{DEM}/1m/Projects/{project}/TIFF/USGS_1M_12_x51y{y}_{project}.tif", 1)
            a, x0, y0 = c.box(*box, workers=24)
            a = a[..., 0]
            a[a < -1000] = np.nan
            store.add(name, a, x0, y0, c.dx, c.dy, 26912)
            print(name, a.shape, f"{100 * np.isfinite(a).mean():.0f} % known, {c.remote.read_bytes / 1e6:.0f} MB", flush=True)


def far():
    store = Store("dem_far")
    for lat in (43, 44, 45):
        for west in (110, 111, 112):
            name = f"n{lat}w{west}"
            if store.has(name):
                continue
            c = Cog(f"{DEM}/13/TIFF/current/{name}/USGS_13_{name}.tif", 2)
            a = c.window(0, c.rows, 0, c.cols)[..., 0]
            a[a < -1000] = np.nan
            store.add(name, a, c.x0, c.y0, c.dx, c.dy, 4269)
            print(name, a.shape, f"{c.remote.read_bytes / 1e6:.0f} MB", flush=True)


def sentinel():
    store = Store("s2_20220721")
    box = window(32612)
    if not os.path.exists(os.path.join(store.folder, "scene.json")):
        q = urllib.request.Request(S2 + SCENE + ".json", headers=AGENT)
        open(os.path.join(store.folder, "scene.json"), "wb").write(urllib.request.urlopen(q, timeout=60).read())
    for band in ("B04", "B03", "B02", "B08", "B11", "SCL"):
        if not store.has(band):
            c = Cog(S2 + band + ".tif", 0)
            a, x0, y0 = c.box(*box)
            store.add(band, a[..., 0], x0, y0, c.dx, c.dy, 32612)
            print(band, a.shape, f"{c.remote.read_bytes / 1e6:.0f} MB", flush=True)
    # The four tiles round about at 40 m, for the land beyond the square: one pass of the satellite, half a minute.
    for tile in ("WP", "VP", "WN", "VN"):
        for band in ("B04", "B03", "B02", "B08", "B11"):
            name = f"{band}_far_{tile}"
            if not store.has(name):
                scene = SCENE.replace("WP", tile)
                c = Cog(f"https://sentinel-cogs.s3.us-west-2.amazonaws.com/sentinel-s2-l2a-cogs/12/T/{tile}/2022/7/{scene}/{band}.tif", 2 if band != "B11" else 1)
                a = c.window(0, c.rows, 0, c.cols)[..., 0]
                store.add(name, a, c.x0, c.y0, c.dx, c.dy, 32612)
                print(name, a.shape, f"{c.remote.read_bytes / 1e6:.0f} MB", flush=True)


def naip():
    """The aerial photographs of July 2022, found through the Planetary Computer's catalogue (Microsoft's open copy of the USDA's files)."""
    store = Store("naip_2022")
    listing = os.path.join(store.folder, "catalogue.json")
    if not os.path.exists(listing):
        ask = json.dumps({"collections": ["naip"], "bbox": [-110.97, 43.44, -110.35, 43.90], "datetime": "2022-01-01/2022-12-31", "limit": 200}).encode()
        q = urllib.request.Request("https://planetarycomputer.microsoft.com/api/stac/v1/search", ask, {**AGENT, "Content-Type": "application/json"})
        open(listing, "wb").write(urllib.request.urlopen(q, timeout=90).read())
    # The near texture's rectangle, in the plane's true metres, with a margin.
    e, n = to_map(np.array(NEAR[:2]), np.array(NEAR[2:]))
    corners = np.meshgrid([e.min() - 100, e.max() + 100], [n.min() - 100, n.max() + 100])
    nx, ny = transformer(26912).transform(corners[0].ravel(), corners[1].ravel())
    box, close = window(26912), (nx.min(), nx.max(), ny.min(), ny.max())
    token, read = None, 0
    for item in sorted(json.load(open(listing))["features"], key=lambda f: f["id"]):
        x0, y0, x1, y1 = item["properties"]["proj:bbox"]
        for name, level, b in ((item["id"] + "_near", 2, close), (item["id"] + "_far", 3, box)):
            if store.has(name) or x1 <= b[0] or x0 >= b[1] or y1 <= b[2] or y0 >= b[3]:
                continue
            for attempt in range(3):
                try:
                    token = token or json.load(urllib.request.urlopen(urllib.request.Request("https://planetarycomputer.microsoft.com/api/sas/v1/token/naip", headers=AGENT), timeout=60))["token"]
                    c = Cog(item["assets"]["image"]["href"] + "?" + token, level)
                    a, ax, ay = c.box(*b, workers=32)
                    break
                except Exception as error:          # the token lasts three quarters of an hour
                    if attempt == 2:
                        raise
                    token = None
            store.add(name, a, ax, ay, c.dx, c.dy, 26912, date=item["properties"]["datetime"][:10])
            read += c.remote.read_bytes
            print(name, a.shape, f"{read / 1e6:.0f} MB so far", flush=True)


def main():
    for what in sys.argv[1:]:
        {"lidar": lidar, "cliffs": cliffs, "far": far, "sentinel": sentinel, "naip": naip}[what]()
    print("fetched:", " ".join(sys.argv[1:]))


if __name__ == "__main__":
    main()
