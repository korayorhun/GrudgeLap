"""Downloads the two scans the ground cover needs into Import/World/Cover/textures/<name>: the soil under the grass and the bark of the twigs. Both CC0, from Poly Haven.

Usage: python -I cover_fetch.py [out folder]
The soil belongs to the ground's own material; the plants only stand on it. The twigs of the litter patches name their bark in their .glb."""
import json
import os
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.normpath(os.path.join(HERE, "..", "..", "Import", "World", "Cover", "textures"))
HEADERS = {"User-Agent": "Mozilla/5.0 (asset fetch)"}
# name: (resolution, maps)
SCANS = {
    "forrest_ground_03": ("4k", ("Diffuse", "nor_gl", "Rough", "AO", "Displacement")),      # Rob Tuytel: bare soil under a mat of dead stems
    "bark_willow_02": ("1k", ("Diffuse", "nor_gl", "Rough")),                                # Charlotte Baglioni: grey, stringy bark
}


def get(url, tries=5):
    for a in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=300) as r:
                return r.read()
        except OSError:
            if a == tries - 1:
                raise
            time.sleep(3 * (a + 1))


def main():
    for name, (size, maps) in SCANS.items():
        folder = os.path.join(OUT, name)
        os.makedirs(folder, exist_ok=True)
        files = json.loads(get(f"https://api.polyhaven.com/files/{name}"))
        for kind in maps:
            f = files[kind][size]["jpg"]
            path = os.path.join(folder, os.path.basename(f["url"]))
            if not (os.path.exists(path) and os.path.getsize(path) == f["size"]):
                data = get(f["url"])
                assert len(data) == f["size"], (f["url"], len(data), f["size"])
                with open(path, "wb") as out:
                    out.write(data)
            print(name, kind, os.path.basename(path), os.path.getsize(path))


if __name__ == "__main__":
    main()
