"""Fetches the CC0 scans the building textures are composed from (Poly Haven) into Import/World/Buildings/scans/<name>.
Usage: python -I buildings_fetch.py            fetches what is missing; a scan the shared Import/PolyHaven folder already has is not fetched again.
All of them are CC0 (https://polyhaven.com/license). The user agent is a plain one: requests carry nothing about the project."""
import concurrent.futures as cf
import json, os, time, urllib.error, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.normpath(os.path.join(HERE, "..", "..", "Import", "World", "Buildings", "scans"))
UA = {"User-Agent": "Mozilla/5.0 (asset fetch)"}
KINDS = {"Diffuse": "diff", "nor_gl": "nor_gl", "Rough": "rough", "AO": "ao", "Displacement": "disp"}
SCANS = {   # name: resolution; exactly the ones buildings_textures.py uses
    "wood_planks_grey": "4k", "weathered_planks": "4k", "old_planks_02": "4k", "weathered_brown_planks": "4k", "rough_wood": "2k", "beam_wall_01": "2k",
    "peeling_painted_wall": "4k", "red_plaster_weathered": "2k", "painted_plaster_wall": "2k", "worn_mossy_plasterwall": "2k", "rough_concrete": "2k",
    "rusty_metal_02": "2k", "rusty_metal_04": "2k", "rust_coarse_01": "2k", "corrugated_iron": "2k",
    "garage_floor": "2k", "rock_boulder_dry": "2k", "gravel_ground_01": "2k",
}


def get(url, tries=6):
    for k in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=300) as r: return r.read()
        except (urllib.error.URLError, OSError) as e:
            if k == tries - 1 or (isinstance(e, urllib.error.HTTPError) and e.code < 500 and e.code != 429): raise
            time.sleep(2.0 * (k + 1))


def fetch(item):
    name, res = item; folder = os.path.join(OUT, name); files = json.loads(get(f"https://api.polyhaven.com/files/{name}")); n = 0
    for kind, short in KINDS.items():
        if kind not in files or res not in files[kind]: continue
        fmt = "jpg" if "jpg" in files[kind][res] else next(iter(files[kind][res])); e = files[kind][res][fmt]; path = os.path.join(folder, f"{name}_{short}.{fmt}")
        if os.path.exists(path) and os.path.getsize(path) == e.get("size", os.path.getsize(path)): continue
        os.makedirs(folder, exist_ok=True); data = get(e["url"]); open(path + ".part", "wb").write(data); os.replace(path + ".part", path); n += len(data)
    return name, n


if __name__ == "__main__":
    with cf.ThreadPoolExecutor(3) as pool:
        for name, n in pool.map(fetch, SCANS.items()): print(f"{name}: {n / 1e6:.1f} MB", flush=True)
