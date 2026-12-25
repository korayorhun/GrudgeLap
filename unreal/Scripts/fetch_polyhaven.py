"""Downloads CC0 Poly Haven models (glTF) and textures for the level into Import/PolyHaven.
Usage: python -I fetch_polyhaven.py <out dir> [name ...]     (names: only these; without any, everything below)
Every file is listed in https://api.polyhaven.com/files/<asset>; models come as .gltf + .bin + textures.
The glTF packages ship the base colour as a JPEG without alpha; the cut-out of leaves and grass blades is a
separate map ("Alpha", "twig_alpha"), fetched as PNG into the model's textures folder for the scripts that prepare it."""
import concurrent.futures as cf
import http.client, json, os, sys, time, urllib.error, urllib.request

out = sys.argv[1]
only = set(sys.argv[2:])
# Name: the texture resolution wanted. The geometry is the same at every resolution.
MODELS = {
    # until 0.81
    "grass_medium_01": "2k", "grass_medium_02": "2k", "shrub_02": "2k", "shrub_03": "2k", "shrub_04": "2k", "island_tree_02": "2k",
    "jacaranda_tree": "2k", "tree_small_02": "2k", "rock_07": "2k", "rock_09": "2k", "boulder_01": "2k",
    # 0.90: stones
    "rock_moss_set_02": "2k", "namaqualand_boulder_02": "2k", "namaqualand_boulder_05": "2k", "namaqualand_stones_01": "2k",
}
TEXTURES = {
    "asphalt_02": "2k", "aerial_grass_rock": "2k", "brown_mud_dry": "2k", "grass_path_2": "2k", "dirt_floor": "2k",
    # 0.90
    "red_dirt_mud_01": "4k", "gravel_ground_01": "4k", "grass_ground": "4k", "grass_path_3": "4k", "park_dirt": "4k", "weathered_planks": "2k",
}
# A plain client name: requests to other people's servers carry nothing about this project.
HEADERS = {"User-Agent": "Mozilla/5.0 (asset fetch)"}


def get(url, tries=6):
    """The server drops a connection now and then among hundreds of files: wait a little and ask again."""
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=300) as r:
                return r.read()
        except (urllib.error.URLError, http.client.HTTPException, OSError) as error:
            if attempt == tries - 1 or (isinstance(error, urllib.error.HTTPError) and error.code < 500 and error.code != 429):
                raise
            time.sleep(2.0 * (attempt + 1))


def save(url, path, size=0):
    """Fetches a file unless it is there whole; writes it under another name first, so a broken download is not taken for it."""
    if os.path.exists(path) and (os.path.getsize(path) == size if size else os.path.getsize(path) > 0):
        return 0
    os.makedirs(os.path.dirname(path), exist_ok=True)
    data = get(url)
    with open(path + ".part", "wb") as f:
        f.write(data)
    os.replace(path + ".part", path)
    return len(data)


def model_files(asset, res):
    files = json.loads(get(f"https://api.polyhaven.com/files/{asset}"))
    entry = files["gltf"].get(res, next(iter(files["gltf"].values())))["gltf"]
    folder = os.path.join(out, "models", asset)
    wanted = [(entry["url"], os.path.join(folder, os.path.basename(entry["url"])), entry.get("size", 0))]
    wanted += [(inc["url"], os.path.join(folder, rel), inc.get("size", 0)) for rel, inc in entry.get("include", {}).items()]
    for kind in files:
        if (kind.lower().endswith("alpha") or kind.lower().endswith("translucency")) and res in files[kind]:
            fmt = "png" if "png" in files[kind][res] else next(iter(files[kind][res]))
            url = files[kind][res][fmt]
            wanted.append((url["url"], os.path.join(folder, "textures", os.path.basename(url["url"])), url.get("size", 0)))
    return wanted


def texture_files(asset, res):
    files = json.loads(get(f"https://api.polyhaven.com/files/{asset}"))
    folder = os.path.join(out, "textures", asset)
    wanted = []
    for kind in ["Diffuse", "nor_gl", "Rough", "AO", "Displacement", "arm"]:
        if kind in files and res in files[kind]:
            fmt = "jpg" if "jpg" in files[kind][res] else next(iter(files[kind][res]))
            url = files[kind][res][fmt]
            wanted.append((url["url"], os.path.join(folder, os.path.basename(url["url"])), url.get("size", 0)))
    return wanted


unknown = only - set(MODELS) - set(TEXTURES)
if unknown:
    sys.exit(f"not in the lists above: {', '.join(sorted(unknown))}")
jobs = [(model_files, a, r) for a, r in MODELS.items() if not only or a in only] + [(texture_files, a, r) for a, r in TEXTURES.items() if not only or a in only]
with cf.ThreadPoolExecutor(4) as pool:
    lists = list(pool.map(lambda job: job[0](job[1], job[2]), jobs))
    wanted = [item for one in lists for item in one]
    sizes = list(pool.map(lambda item: save(*item), wanted))
print(f"{len(jobs)} assets, {len(wanted)} files, {sum(sizes) / 1e6:.0f} MB fetched, {sum(1 for s in sizes if s == 0)} already there")
