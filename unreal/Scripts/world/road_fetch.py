"""Fetches the CC0 scans the road package is made of (Poly Haven, ambientCG) into Import/World/Road/src/<asset>/.
Usage: python -I road_fetch.py [asset ...]      (names: only these; without any, everything below)
The scans that fetch_polyhaven.py already keeps in Import/PolyHaven are read from there and not fetched again.
Requests carry a plain client name and nothing about this project."""
import http.client, io, json, os, sys, time, urllib.error, urllib.request, zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC = os.path.join(ROOT, "Import", "World", "Road", "src")
HEADERS = {"User-Agent": "Mozilla/5.0 (asset fetch)"}
# Poly Haven asset: {map: (resolution, format)}
POLYHAVEN = {
    "aerial_asphalt_01": {"Diffuse": ("8k", "jpg"), "Displacement": ("8k", "png"), "Rough": ("4k", "jpg"), "nor_gl": ("4k", "jpg")},
    "asphalt_floor": {"Diffuse": ("4k", "jpg"), "Displacement": ("4k", "png"), "Rough": ("4k", "jpg"), "nor_gl": ("4k", "jpg"), "AO": ("4k", "jpg")},
    "gravel_stones": {"Diffuse": ("4k", "jpg"), "Displacement": ("4k", "png"), "Rough": ("4k", "jpg"), "nor_gl": ("4k", "jpg"), "AO": ("4k", "jpg")},
    "rocky_gravel": {"Diffuse": ("4k", "jpg"), "Displacement": ("4k", "png"), "Rough": ("4k", "jpg"), "nor_gl": ("4k", "jpg"), "AO": ("4k", "jpg")},
}
# ambientCG asset: the package to take
AMBIENTCG = {}


def get(url, tries=6):
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=300) as r:
                return r.read()
        except (urllib.error.URLError, http.client.HTTPException, OSError) as error:
            if attempt == tries - 1 or (isinstance(error, urllib.error.HTTPError) and error.code < 500 and error.code != 429):
                raise
            time.sleep(3.0 * (attempt + 1))


def store(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".part", "wb") as f:
        f.write(data)
    os.replace(path + ".part", path)


def main():
    only = set(sys.argv[1:])
    for asset, maps in POLYHAVEN.items():
        if only and asset not in only:
            continue
        files = None
        for kind, (res, fmt) in maps.items():
            stem = {"Diffuse": "diff", "Displacement": "disp", "Rough": "rough", "nor_gl": "nor_gl", "AO": "ao"}[kind]
            path = os.path.join(SRC, asset, f"{asset}_{stem}_{res}.{fmt}")
            if os.path.exists(path) and os.path.getsize(path) > 0:
                continue
            files = files or json.loads(get(f"https://api.polyhaven.com/files/{asset}"))
            entry = files[kind][res][fmt]
            data = get(entry["url"])
            if len(data) != entry["size"]:
                raise RuntimeError(f"{path}: {len(data)} bytes, expected {entry['size']}")
            store(path, data)
            print(os.path.basename(path), len(data))
    for asset, package in AMBIENTCG.items():
        if only and asset not in only:
            continue
        folder = os.path.join(SRC, asset)
        if os.path.isdir(folder) and os.listdir(folder):
            continue
        data = get(f"https://ambientcg.com/get?file={asset}_{package}.zip")
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            for name in z.namelist():
                base = os.path.basename(name)
                if base.lower().endswith((".jpg", ".png")):   # the maps only, by their bare names
                    store(os.path.join(folder, base), z.read(name))
        print(asset, len(data), os.listdir(folder))
    print("sources in", SRC)


if __name__ == "__main__":
    main()
