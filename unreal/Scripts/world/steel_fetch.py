"""Fetches the free sources of the steel package into Import/World/Steel/_src (git-ignored): CC0 scans from Poly Haven and
the OFL font Overpass, the open drawing of the American road alphabet. Run: python -I steel_fetch.py
Everything is untrusted data: images and fonts only, nothing of it is executed."""
import http.client, json, os, time, urllib.error, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.normpath(os.path.join(HERE, "..", "..", "Import", "World", "Steel", "_src"))
HEADERS = {"User-Agent": "Mozilla/5.0 (asset fetch)"}
# Poly Haven (CC0): name, resolution
SCANS = {
    "rusty_metal_02": "2k",        # white paint with orange rust spots, 1 m
    "rusty_metal_04": "4k",        # white paint peeling off dark rust, 2 m
    "rusty_metal_sheet": "2k",     # grey sheet under a film of rust, 2 m
    "rust_coarse_01": "4k",        # solid rust, 2.2 m
    "blue_metal_plate": "4k",      # gloss paint on plate: scratches, dents, 2.5 m
    "green_metal_rust": "2k",      # thick paint on a tank, 1 m
    "concrete_layers": "4k",       # board marks with fins and cracks, 1.55 m
    "concrete_layers_02": "4k",    # board marks, softer, 2 m
    "concrete_wall_007": "4k",     # board marks, scaling, 2.16 m
    "concrete_wall_008": "4k",     # panel formwork, 2.7 m
    "concrete_wall_009": "4k",     # smooth formwork with bug holes, 1.8 m
    "concrete_slab_wall": "2k",
    "concrete_debris": "2k",       # broken concrete, for the chips' faces
}
# Overpass: SIL Open Font License 1.1, Red Hat / Delve Fonts; the variable font as Google Fonts publishes it, with its licence text.
FONTS = {
    "Overpass[wght].ttf": "https://raw.githubusercontent.com/google/fonts/main/ofl/overpass/Overpass%5Bwght%5D.ttf",
    "OFL.txt": "https://raw.githubusercontent.com/google/fonts/main/ofl/overpass/OFL.txt",
}


def get(url, tries=6):
    for k in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=300) as r:
                return r.read()
        except (urllib.error.URLError, http.client.HTTPException, OSError) as e:
            if k == tries - 1 or (isinstance(e, urllib.error.HTTPError) and e.code < 500 and e.code != 429): raise
            time.sleep(3 * (k + 1))


def save(url, path, size=0):
    if os.path.exists(path) and (os.path.getsize(path) == size if size else os.path.getsize(path) > 0): return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    data = get(url)
    with open(path + ".part", "wb") as f: f.write(data)
    os.replace(path + ".part", path); print("fetched", os.path.relpath(path, SRC), len(data) // 1000, "kB", flush=True)


def main():
    for name, res in SCANS.items():
        files = json.loads(get(f"https://api.polyhaven.com/files/{name}"))
        for kind in ("Diffuse", "nor_gl", "Rough", "Displacement"):
            if kind not in files: continue
            r = res if res in files[kind] else sorted(files[kind])[0]; entry = files[kind][r]
            u = entry.get("jpg") or entry.get("png") or next(iter(entry.values()))
            save(u["url"], os.path.join(SRC, name, os.path.basename(u["url"])), u.get("size", 0))
    for name, url in FONTS.items(): save(url, os.path.join(SRC, "font", name))


if __name__ == "__main__":
    main()
